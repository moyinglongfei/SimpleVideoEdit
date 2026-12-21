from contextlib import suppress
from contextvars import ContextVar
from os.path import normcase
from pathlib import Path
from typing import Any
from uuid import uuid4

from service.workspace import require_workspace_project_id
from database.connection import DatabaseError
from database.repositories import ae_projects
from exceptions import AfterEffectsError
from exceptions.ae_project import AE_PROJECT_FAILURES
from model.ae_project import AeCreateProjectArgs, ProjectFileArgs, AeReadProjectArgs, UpdateProjectArgs
from tools.runtime.operation_log import record_project_path
from utils.file_names import _valid_name
from utils.time import read_time_jsx

from ..adapters.jsxAep.connection import evaluate, read_script

PROJECTS_DIR = Path(__file__).resolve().parents[3] / "projects"
_COMMON_JSX = read_time_jsx() + "\n" + "\n".join(
    read_script(name) for name in ("property_access.jsx", "layer_snapshot.jsx", "project_common.jsx")
)
native_revision_guard: ContextVar[int | None] = ContextVar("ae_native_revision_guard", default=None)
deferred_edit: ContextVar[bool] = ContextVar("ae_deferred_edit", default=False)


def _error(code: str) -> AfterEffectsError:
    return AfterEffectsError(code, *AE_PROJECT_FAILURES[code])


def _project_path(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or path.suffix.lower() != ".aep" or not _valid_name(path.name):
        raise _error("ae_invalid_project_path")
    try:
        if path.is_symlink():
            raise _error("ae_invalid_project_path")
        return path.resolve()
    except (OSError, ValueError, RuntimeError) as error:
        raise _error("ae_invalid_project_path") from error


def _managed_path(value: str, *, new_file: bool = False) -> Path:
    path = _project_path(value)
    root = PROJECTS_DIR.resolve()
    if not path.is_relative_to(root) or len(path.relative_to(root).parts) > 2:
        raise _error("ae_project_outside_projects")
    if new_file and path.parent == root:
        path = _project_path(str(root / path.stem / path.name))
        if path.parent.parent != root:
            raise _error("ae_project_outside_projects")
    if path.parent != root and not _valid_name(path.parent.name):
        raise _error("ae_invalid_project_path")
    return path


def _prepare_destination(path: Path) -> bool:
    if path.exists():
        raise _error("ae_project_exists")
    try:
        PROJECTS_DIR.mkdir(exist_ok=True)
        if path.parent == PROJECTS_DIR.resolve():
            return False
        path.parent.mkdir()
    except FileExistsError as error:
        if not path.parent.is_dir():
            raise _error("ae_project_directory_failed") from error
        return False
    except OSError as error:
        raise _error("ae_project_directory_failed") from error
    return True


def _call(operation: str, arguments: dict[str, Any], *, timeout: float = 10, shared_script: str = "") -> dict[str, Any]:
    script = "\n".join((_COMMON_JSX, shared_script, read_script(f"{operation}.jsx")))
    if (revision := native_revision_guard.get()) is not None:
        arguments = {**arguments, "expected_native_revision": revision}
    if deferred_edit.get():
        arguments = {**arguments, "defer_save": True}
    result = evaluate(script, arguments, timeout=timeout)
    if not isinstance(result, dict):
        raise AfterEffectsError("ae_result_invalid", 502, "After Effects 返回了无法识别的工程结果。")
    failure = result.get("failure")
    if isinstance(failure, str) and failure in AE_PROJECT_FAILURES:
        details = result.get("details")
        raise AfterEffectsError(failure, *AE_PROJECT_FAILURES[failure], details=details if isinstance(details, dict) else None)
    return result


def _confirm_project(result: dict[str, Any], expected: Path | None) -> Path | None:
    actual = result.get("project_path")
    if actual is None and expected is None and "project_path" in result:
        return None
    if not isinstance(actual, str) or not actual:
        raise AfterEffectsError("ae_result_invalid", 502, "After Effects 未返回工程路径。")
    path = _project_path(actual)
    if expected is not None and path != expected:
        raise _error("ae_project_mismatch")
    return path


def _target_path(args: AeReadProjectArgs) -> Path | None:
    if args.project_id is not None:
        try:
            path = ae_projects.get_project_path(args.project_id)
        except DatabaseError as error:
            raise _error("ae_project_catalog_unavailable") from error
        if path is None:
            raise _error("ae_project_not_found")
        return _project_path(path)
    return _project_path(args.project_path) if args.project_path is not None else None


def workspace_project_args[T: AeReadProjectArgs](args: T) -> T:
    project_id = require_workspace_project_id(args.project_id, project_type="ae")
    target = args.model_copy(update={"project_id": project_id, "project_path": None})
    if args.project_path is not None and _target_path(args) != _target_path(target):
        raise AfterEffectsError("workspace_project_mismatch", 409, "指定路径与工作间关联的 AE 工程不一致。")
    return target


def _save_snapshot(result: dict[str, Any], path: Path, *, action: str | None = None) -> dict[str, Any]:
    sources = result.get("media_paths")
    if not isinstance(sources, list) or any(not isinstance(source, str) or not Path(source).is_absolute() for source in sources):
        raise AfterEffectsError("ae_result_invalid", 502, "After Effects 返回了无法识别的素材路径。")
    folders = result.get("folders")
    media_folder_ids = result.get("media_folder_ids")
    if not isinstance(folders, list) or not isinstance(media_folder_ids, dict) or any(
        not isinstance(folder, dict) or type(folder.get("folder_id")) is not int
        or "parent_folder_id" not in folder or not isinstance(folder.get("name"), str)
        for folder in folders
    ):
        raise AfterEffectsError("ae_result_invalid", 502, "After Effects 返回了无法识别的项目面板文件夹。")
    try:
        resolved_paths = {source: str(Path(source).resolve()) for source in dict.fromkeys(sources)}
        media = {normcase(resolved): resolved for resolved in resolved_paths.values()}
    except (OSError, ValueError, RuntimeError) as error:
        raise AfterEffectsError("ae_result_invalid", 502, "无法规范化 AE 工程的素材路径。") from error
    folder_ids = {folder["folder_id"] for folder in folders}
    locations: dict[str, set[int]] = {path: set() for path in media.values()}
    for source, ids in media_folder_ids.items():
        if source not in resolved_paths or not isinstance(ids, list) or any(
            type(value) is not int or value not in folder_ids for value in ids
        ):
            raise AfterEffectsError("ae_result_invalid", 502, "After Effects 返回了无法识别的素材文件夹位置。")
        locations[media[normcase(resolved_paths[source])]].update(ids)
    snapshot = {key: value for key, value in result.items() if key != "saved"}
    snapshot.update(project_path=str(path), project_name=path.stem, media_paths=[media[key] for key in sorted(media)],
                    media_folder_ids={source: sorted(ids) for source, ids in locations.items()})
    for composition in snapshot["compositions"]:
        for layer in composition.get("layers", []):
            source = layer.get("source")
            if source is not None and source.get("path") in resolved_paths:
                source["path"] = media[normcase(resolved_paths[source["path"]])]
    record_project_path(path)
    try:
        return {**result, **ae_projects.save_project(path, snapshot, action=action)}
    except DatabaseError as error:
        raise AfterEffectsError("ae_project_catalog_unavailable", 503, "已读取 AE 工程，但无法写入工程目录。",
                                details={"project_path": str(path)}) from error


def _save_switched_project(result: dict[str, Any], path: Path, *, action: str | None = None) -> dict[str, Any]:
    previous = result.pop("previous_snapshot", None)
    if previous is not None:
        if not isinstance(previous, dict):
            raise AfterEffectsError("ae_result_invalid", 502, "After Effects 返回了无法识别的前一工程快照。")
        previous_path = _confirm_project(previous, None)
        if previous_path is not None:
            _save_snapshot(previous, previous_path)
    return _save_snapshot(result, path, action=action)


def ae_create_project(args: AeCreateProjectArgs) -> dict[str, Any]:
    """创建并保存一个新的 AE 工程。"""
    name = args.project_name
    if name is not None and not _valid_name(name):
        raise _error("ae_invalid_project_path")
    value = str(PROJECTS_DIR / name / f"{name}.aep") if name is not None else args.project_path
    assert value is not None
    path = _managed_path(value, new_file=True)
    created_directory = _prepare_destination(path)
    try:
        result = _call("create_project", {"project_path": str(path)}, timeout=30)
        _confirm_project(result, path)
        if result.get("saved") is not True or not path.is_file():
            raise _error("ae_project_save_failed")
        return _save_switched_project(result, path, action="ae_create_project")
    except AfterEffectsError as error:
        if created_directory and error.code != "ae_bridge_timeout":
            with suppress(OSError):
                path.parent.rmdir()
        raise


def ae_read_project(args: AeReadProjectArgs, *, comp_ids: list[int] | None = None) -> dict[str, Any]:
    """读取合成、图层和素材目录，或按 ID 查询最近登记的工程快照。"""
    if args.project_id is not None:
        try:
            result = ae_projects.get_project(args.project_id)
        except DatabaseError as error:
            raise _error("ae_project_catalog_unavailable") from error
        if result is None:
            raise _error("ae_project_not_found")
        record_project_path(Path(result["project_path"]))
        return result
    path = _target_path(args)
    result = _call("read_project", {"project_path": str(path) if path else None, "comp_ids": comp_ids}, timeout=30)
    actual = _confirm_project(result, path)
    if actual is not None:
        return _save_snapshot(result, actual)
    for comp in result["compositions"]:
        comp.setdefault("layers", [])
    return result


def ae_open_project(args: ProjectFileArgs) -> dict[str, Any]:
    """打开指定的 .aep 文件并读取工程信息。"""
    path = _target_path(args) or _target_path(workspace_project_args(args))
    assert path is not None
    if not path.is_file():
        raise _error("ae_project_not_found")
    result = _call("open_project", {"project_path": str(path)}, timeout=30)
    _confirm_project(result, path)
    return {**_save_switched_project(result, path), "opened": True}


def ae_activate_project(args: AeReadProjectArgs, *, reuse_revision: bool = False, comp_ids: list[int] | None = None) -> dict[str, Any]:
    """读取选定工程的实时快照，必要时先切换到该工程。"""
    path = _target_path(args)
    if path is None:
        return ae_read_project(args)
    comp_ids = list(dict.fromkeys(comp_id for comp_id in (*(comp_ids or []), getattr(args, "comp_id", None),
                                                           getattr(args, "target_comp_id", None))
                                  if comp_id is not None)) or None
    if reuse_revision and args.project_id is not None:
        state = _call("watch_state", {}, timeout=8)
        live_path, revision = state.get("project_path"), state.get("revision")
        if isinstance(live_path, str) and normcase(str(Path(live_path).resolve())) == normcase(str(path)) and type(revision) is int:
            cached = ae_projects.get_revision_snapshot(args.project_id, revision, state.get("active_comp_id"), comp_ids)
            if cached is not None:
                return cached
    try:
        return ae_read_project(AeReadProjectArgs(project_path=str(path)), comp_ids=comp_ids)
    except AfterEffectsError as error:
        if error.code not in {"ae_project_mismatch", "ae_no_project"}:
            raise
    opened = ae_open_project(ProjectFileArgs(project_path=str(path)))
    return ae_read_project(AeReadProjectArgs(project_path=str(path)), comp_ids=comp_ids) if comp_ids else opened


def ensure_project_open(args: AeReadProjectArgs) -> None:
    path = _target_path(args)
    assert path is not None
    state = _call("watch_state", {}, timeout=8)
    active = state.get("project_path")
    if not isinstance(active, str) or normcase(active) != normcase(str(path)):
        ae_open_project(ProjectFileArgs(project_path=str(path)))


def ae_close_project(args: AeReadProjectArgs) -> dict[str, Any]:
    """保存并关闭当前工程，保留 AE 进程。"""
    path = _target_path(args)
    recovery_path = PROJECTS_DIR.resolve() / f"AE-Recovery-{uuid4().hex}.aep"
    _prepare_destination(recovery_path)
    result = _call("close_project", {
        "project_path": str(path) if path is not None else None,
        "recovery_path": str(recovery_path),
    }, timeout=30)
    if result.get("closed") is not True:
        raise _error("ae_project_close_failed")
    actual = _confirm_project(result, path)
    if actual is not None:
        snapshot = result.pop("snapshot", None)
        if not isinstance(snapshot, dict):
            raise AfterEffectsError("ae_result_invalid", 502, "关闭后未收到 AE 工程快照。")
        _confirm_project(snapshot, actual)
        stored = _save_snapshot(snapshot, actual)
        result["project_id"] = stored["project_id"]
        result["edit_version"] = stored["edit_version"]
    return result


def ae_save_project(args: AeReadProjectArgs) -> dict[str, Any]:
    """立即保存工作间的 AE 工程，并同步保存时间和工程快照。"""
    path = _target_path(args)
    result = _call("save_project", {"project_path": str(path) if path else None}, timeout=30)
    actual = _confirm_project(result, path)
    if result.get("saved") is not True or actual is None or not actual.is_file():
        raise _error("ae_project_save_failed")
    stored = _save_snapshot(result, actual, action="ae_save_project")
    return {key: stored[key] for key in ("project_id", "project_path", "edit_version", "saved_at", "saved")}


def update_project(args: UpdateProjectArgs) -> dict[str, Any]:
    """更新当前工程的色深并保存，或另存为一个新的 .aep。"""
    current = _target_path(args)
    destination = _managed_path(args.save_as, new_file=True) if args.save_as is not None else None
    created_directory = _prepare_destination(destination) if destination is not None else False
    try:
        result = _call("update_project", {
            "project_path": str(current) if current else None,
            "save_as": str(destination) if destination else None,
            "bits_per_channel": args.bits_per_channel,
        }, timeout=30)
        actual = _confirm_project(result, destination or current)
        if result.get("saved") is not True or actual is None or not actual.is_file():
            raise _error("ae_project_save_failed")
        return _save_snapshot(result, actual, action="update_project")
    except AfterEffectsError as error:
        if destination is not None and created_directory and error.code != "ae_bridge_timeout":
            with suppress(OSError):
                destination.parent.rmdir()
        raise


def delete_project(args: ProjectFileArgs) -> dict[str, Any]:
    """把未打开的工程文件改名为可恢复的副本。"""
    requested = _target_path(args) or _target_path(workspace_project_args(args))
    assert requested is not None
    path = _managed_path(str(requested))
    if not path.is_file():
        raise _error("ae_project_not_found")
    deleted = path.with_name(f".ae-{uuid4().hex}.deleted")
    result = _call("delete_project", {"project_path": str(path), "deleted_path": str(deleted)})
    if result.get("deleted") is not True or path.exists() or not deleted.is_file():
        raise _error("ae_project_delete_failed")
    record_project_path(path)
    try:
        project_id = ae_projects.remove_project(path)
    except DatabaseError as error:
        try:
            if path.exists():
                raise FileExistsError(path)
            deleted.rename(path)
        except OSError:
            raise AfterEffectsError("ae_project_catalog_unavailable", 503, "工程已移到可恢复位置，目录记录尚未删除。",
                                    details={"project_path": str(path), "deleted_path": str(deleted)}) from error
        raise _error("ae_project_catalog_unavailable") from error
    return {"deleted": True, "project_id": project_id, "project_path": str(path), "deleted_path": str(deleted)}


def ae_list_projects() -> list[dict[str, Any]]:
    """列出 SQLite 中已登记的 AE 工程。"""
    try:
        return ae_projects.list_projects()
    except DatabaseError as error:
        raise _error("ae_project_catalog_unavailable") from error
