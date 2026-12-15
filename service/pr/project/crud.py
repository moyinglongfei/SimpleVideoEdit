from contextlib import suppress
from pathlib import Path
from typing import Any

from database.repositories.scripts import get_script_context
from exceptions import PremiereError
from exceptions.create_project import CREATE_PROJECT_FAILURES, INVALID_PROJECT_NAME
from exceptions.premiere_tools import (
    ORGANIZE_ASSETS_FAILURES, READ_PROJECT_FAILURES, READ_PROJECT_PATH_MISMATCH, SAVE_PROJECT_FAILURES,
    SWITCH_PROJECT_FAILURES,
)
from model.pr_project import PrCreateProjectArgs, OrganizeAssetsArgs, PrReadProjectArgs, SaveProjectArgs, SwitchProjectArgs
from service.pr.adapters.index import evaluate, get_active_project, get_workspace_project, run_observation
from service.pr.adapters.pymiere.connection import current_batch_edit
from service.pr.adapters.pymiere.premiere import (
    CREATE_PROJECT_SCRIPT, ORGANIZE_SCRIPT, READ_SNAPSHOT, SAVE_PROJECT_SCRIPT, SWITCH_PROJECT_SCRIPT, WATCH_STATE,
)
from tools.runtime.operation_log import record_project_path
from utils.file_names import _valid_name, asset_type

from .repository import registered_project_path, sync_project


PROJECTS_DIR = Path(__file__).resolve().parents[3] / "projects"
DEFAULT_BINS = {
    "image": "图片", "video": "视频", "audio": "音频", "subtitle": "字幕",
    "graphic": "图形", "project": "工程", "other": "其他",
}


def _project_destination(args: PrCreateProjectArgs) -> Path:
    """计算并校验 projects 下新工程的绝对路径。"""
    if args.project_name is not None:
        name = args.project_name
        if not _valid_name(name):
            raise PremiereError("invalid_project_path", *INVALID_PROJECT_NAME)
        target = PROJECTS_DIR / name / f"{name}.prproj"
    else:
        target = Path(args.project_path or "")
        if target.parent == PROJECTS_DIR:
            target = PROJECTS_DIR / target.stem / target.name

    if (target.parent.parent != PROJECTS_DIR or target.suffix.lower() != ".prproj"
            or not _valid_name(target.parent.name) or not _valid_name(target.name)):
        raise PremiereError("invalid_project_path", *CREATE_PROJECT_FAILURES["invalid_project_path"])
    return target


def pr_create_project(args: PrCreateProjectArgs) -> dict[str, str | bool]:
    """新建工程工具主入口。创建独立目录和 PR 工程。"""
    project = _project_destination(args)
    try:
        PROJECTS_DIR.mkdir(exist_ok=True)
        project.parent.mkdir()
    except FileExistsError as error:
        raise PremiereError("project_exists", *CREATE_PROJECT_FAILURES["project_exists"]) from error
    except OSError as error:
        raise PremiereError("project_directory_failed", *CREATE_PROJECT_FAILURES["project_directory_failed"]) from error

    try:
        record_project_path(project)
        result = evaluate(
            CREATE_PROJECT_SCRIPT, {"project_path": str(project)}, "project_id", CREATE_PROJECT_FAILURES, revision=True,
        )
        if not project.is_file():
            raise PremiereError("project_save_failed", *CREATE_PROJECT_FAILURES["project_save_failed"])
    except Exception:
        with suppress(OSError):
            project.parent.rmdir()
        raise
    return {**result, "saved": True}


def watch_state() -> dict[str, Any] | None:
    """初始化 CEP 监听并读取当前工程的事件计数。"""
    try:
        state = run_observation(WATCH_STATE, (0.5, 2))
    except PremiereError:
        return None
    return state if isinstance(state, dict) and "project_id" in state else None


def read_snapshot(target: dict, *, include_clip_sources: bool = False, media_only: bool = False) -> dict:
    """读取工程的实时快照、活动序列和状态指纹。"""
    return evaluate(
        READ_SNAPSHOT, {"project_id": target["project_id"], "project_path": target["project_path"],
                        "include_clip_sources": include_clip_sources, "media_only": media_only}, "snapshot",
        READ_PROJECT_FAILURES, timeout=(1, 10),
    )


def refresh_project(target: dict, *, include_clip_sources: bool = False) -> dict:
    """同步实时快照到数据库并附上当前编辑版本。"""
    current = read_snapshot(target, include_clip_sources=True) if include_clip_sources else read_snapshot(target)
    current["edit_version"] = sync_project(current["snapshot"])
    return current


def pr_read_project(args: PrReadProjectArgs) -> dict:
    """读取工程工具主入口。核对目标并返回实时工程和版本。"""
    requested_path: Path | None = None
    if args.project_path is not None:
        requested_path = Path(args.project_path).resolve()
        if requested_path.suffix.lower() != ".prproj":
            raise PremiereError("invalid_project_path", *READ_PROJECT_FAILURES["invalid_project_path"])
    target = get_active_project(args.project_id, timeout=(1, 4))
    project_path = Path(target["project_path"]).resolve()
    if requested_path is not None and requested_path != project_path:
        raise PremiereError("project_mismatch", *READ_PROJECT_PATH_MISMATCH)

    record_project_path(project_path)
    current = refresh_project(target)
    return {
        **current["snapshot"],
        **get_script_context(target["project_id"]),
        "project_name": project_path.stem,
        "source": "premiere_live",
        "active_sequence_id": current["active_sequence_id"],
        "edit_version": current["edit_version"],
    }


def _save(project: dict[str, str], *, manual: bool = False) -> dict:
    """校验工程路径后执行 Premiere 保存。"""
    path = Path(project["project_path"]).resolve()
    if path.suffix.lower() != ".prproj":
        raise PremiereError("invalid_project_path", *SAVE_PROJECT_FAILURES["invalid_project_path"])
    record_project_path(path)
    return evaluate(
        SAVE_PROJECT_SCRIPT,
        {"project_id": project["project_id"], "project_path": project["project_path"]},
        "saved",
        SAVE_PROJECT_FAILURES,
        revision=manual,
    )


def pr_save_project(args: SaveProjectArgs) -> dict:
    """手动保存工具主入口。核对当前工程并立即保存。"""
    batch = current_batch_edit()
    if batch is not None:
        batch.save_requested = True
        return {"project_id": batch.target["project_id"], "save_deferred": True}
    return _save(get_workspace_project(args.project_id), manual=True)


def autosave_project(project: dict[str, str], result: dict) -> dict:
    """执行自动保存，并在编辑结果中附带保存状态。"""
    batch = current_batch_edit()
    if batch is not None:
        batch.save_requested = True
        return {**result, "save_deferred": True}
    try:
        _save(project)
    except PremiereError as error:
        return {**result, "saved": False, "save_error": {"code": error.code, "message": str(error)}}
    return {**result, "saved": True}


def pr_activate_project(project_path: str | Path, project_id: str | None = None) -> dict[str, str]:
    """激活工程，核对 Premiere 实际返回的路径与 ID。"""
    path = Path(project_path).resolve()
    if path.suffix.lower() != ".prproj":
        raise PremiereError("invalid_project_path", *SWITCH_PROJECT_FAILURES["invalid_project_path"])
    if not path.is_file():
        raise PremiereError("project_not_found", *SWITCH_PROJECT_FAILURES["project_not_found"])
    record_project_path(path)
    result = evaluate(SWITCH_PROJECT_SCRIPT, {"project_path": str(path), "project_id": project_id},
                      "project_id", SWITCH_PROJECT_FAILURES, timeout=(1, 30))
    actual_path = result.get("project_path")
    actual_id = result.get("project_id")
    if not isinstance(actual_path, str) or not isinstance(actual_id, str) or not actual_id:
        raise PremiereError("project_activation_failed", *SWITCH_PROJECT_FAILURES["project_activation_failed"])
    if Path(actual_path).resolve() != path or (project_id is not None and actual_id != project_id):
        raise PremiereError("project_mismatch", *SWITCH_PROJECT_FAILURES["project_mismatch"])
    return result


def switch_project(args: SwitchProjectArgs) -> dict:
    """切换工程工具主入口。激活指定工程，再读取和登记实际工程。"""
    if args.project_id is not None:
        path = registered_project_path(args.project_id)
    else:
        assert args.project_path is not None
        path = Path(args.project_path)
    target = pr_activate_project(path, args.project_id)
    return pr_read_project(PrReadProjectArgs(project_id=target["project_id"], project_path=target["project_path"]))


def _plan(args: OrganizeAssetsArgs, items: dict) -> list[dict]:
    """根据实际素材项和用户规则生成移动及导入计划。"""
    explicit = {}
    for placement in args.placements:
        path = Path(placement.source_path).resolve()
        if path in explicit and explicit[path] != placement.bin_path:
            raise PremiereError("ambiguous_asset_placement", *ORGANIZE_ASSETS_FAILURES["ambiguous_asset_placement"])
        explicit[path] = placement.bin_path

    jobs = []
    found = set()
    for item_id, item in items.items():
        if not item.get("source_path"):
            continue
        path = Path(item["source_path"]).resolve()
        found.add(path)
        if path in explicit:
            bin_path = explicit[path]
        elif args.organize_existing:
            kind = asset_type(path)
            bin_path = args.bins_by_type.get(kind, ["素材", DEFAULT_BINS[kind]])
        else:
            continue
        jobs.append({"item_id": item_id, "source_path": item["source_path"], "bin_path": bin_path})

    for path, bin_path in explicit.items():
        if path not in found:
            if not path.is_file() or asset_type(path) == "project":
                raise PremiereError("invalid_media", *ORGANIZE_ASSETS_FAILURES["invalid_media"])
            jobs.append({"item_id": None, "source_path": str(path), "bin_path": bin_path})
    return jobs


def organize_assets(args: OrganizeAssetsArgs) -> dict:
    """素材整理工具主入口。读取工程、生成整理计划并保存结果。"""
    target = get_workspace_project(args.project_id)
    items = (read_snapshot(target, media_only=True) if current_batch_edit() else read_snapshot(target))["snapshot"]["media_items"]
    jobs = _plan(args, items)
    result = evaluate(
        ORGANIZE_SCRIPT, {**target, "jobs": jobs}, "project_id", ORGANIZE_ASSETS_FAILURES, revision=True,
    )
    result["organization_errors"] = list(result["organization_errors"].values())
    return autosave_project(target, result)
