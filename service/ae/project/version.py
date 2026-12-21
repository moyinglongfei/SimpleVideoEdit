from collections.abc import Callable

from service.workspace import require_workspace_project_id
from database.repositories import ae_projects
from exceptions import AfterEffectsError
from model.ae_project import AeReadProjectArgs, UpdateProjectArgs

from .crud import (_call, _confirm_project, _error, _save_snapshot, _target_path, ae_activate_project,
                   deferred_edit, native_revision_guard, workspace_project_args)


def _conflict(project: dict, expected: int) -> AfterEffectsError:
    changes = ae_projects.changes_since(project["project_id"], expected)
    return AfterEffectsError("version_conflict", 409, "AE 工程已变化，请根据最新内容重新规划。", details={
        **(changes or {}), "expected_version": expected, "project_path": project["project_path"],
    })


class AeBatchEditRun:
    def __init__(self, args: AeReadProjectArgs, expected_version: int | None, comp_ids: list[int]):
        self.args = workspace_project_args(args)
        current = ae_activate_project(self.args, reuse_revision=True, comp_ids=comp_ids)
        self.project_id = current["project_id"]
        self.version = current["edit_version"]
        self.path = _target_path(self.args)
        assert self.path is not None
        self.revision = current.get("revision")
        if expected_version is None:
            raise AfterEffectsError("project_context_required", 409, "请根据 AE 工程快照规划编辑。", details={
                "project_id": self.project_id, "project_path": str(self.path), "current_version": self.version,
                "context": {"kind": "snapshot", "project": current},
            })
        if self.version != expected_version:
            raise _conflict(current, expected_version)
        self.comp_ids: set[int] = set()
        self.active_comp_id = current.get("active_comp_id")
        self.attempted = False
        self.changed = False
        self.unconfirmed = False

    def invoke(self, execute: Callable[[AeReadProjectArgs], dict], args: AeReadProjectArgs) -> dict:
        args = workspace_project_args(args)
        if args.project_id != self.project_id:
            raise AfterEffectsError("workspace_project_mismatch", 409, "批量编辑必须使用同一个 AE 工程。")
        for field in ("comp_id", "target_comp_id"):
            if (comp_id := getattr(args, field, None)) is not None:
                self.comp_ids.add(comp_id)
        revision_token = native_revision_guard.set(self.revision)
        defer_token = deferred_edit.set(True)
        self.attempted = True
        try:
            result = execute(args)
            revision = result.pop("revision", None)
            if result.pop("deferred", None) is not True or type(revision) is not int:
                raise AfterEffectsError("ae_result_invalid", 502, "AE 未确认批量编辑。")
            self.revision = revision
            self.changed = True
            self.comp_ids.update(result.pop("detail_comp_ids", []))
            for field in ("comp_id", "precomposition_id", "source_comp_id"):
                if type(result.get(field)) is int:
                    self.comp_ids.add(result[field])
            self.active_comp_id = result.get("active_comp_id", self.active_comp_id)
            return {**result, "project_id": self.project_id}
        except Exception:
            self.unconfirmed = True
            raise
        finally:
            deferred_edit.reset(defer_token)
            native_revision_guard.reset(revision_token)

    def finish(self, *, include_changes: bool) -> dict:
        result = {"project_id": self.project_id, "project_path": str(self.path), "edit_version": self.version}
        if not self.attempted:
            return result
        if self.active_comp_id is not None:
            self.comp_ids.add(self.active_comp_id)
        arguments = {"project_path": str(self.path), "comp_ids": sorted(self.comp_ids)}
        token = native_revision_guard.set(None if self.unconfirmed else self.revision)
        try:
            snapshot = _call("read_project" if self.unconfirmed else "save_project", arguments, timeout=90)
        except AfterEffectsError as error:
            result.update(saved=False, save_error={"code": error.code, "message": str(error)})
            native_revision_guard.set(None)
            try:
                snapshot = _call("read_project", arguments, timeout=90)
            except AfterEffectsError:
                result["catalog_error"] = "ae_project_sync_failed"
                return result
        finally:
            native_revision_guard.reset(token)
        _confirm_project(snapshot, self.path)
        stored = _save_snapshot(snapshot, self.path, action="batch_adjust" if self.changed else None)
        result.update(edit_version=stored["edit_version"], saved=snapshot.get("saved") is True)
        if self.unconfirmed and "save_error" not in result:
            result["save_error"] = {"code": "batch_save_deferred", "message": "部分改动未能确认，已同步实际状态，暂未保存工程。"}
        if include_changes:
            changes = ae_projects.changes_since(self.project_id, self.version)
            if changes is not None:
                result["project_changes"] = changes["changes"]
        return result


def execute_edit(
    execute: Callable[[AeReadProjectArgs], dict], args: AeReadProjectArgs, *, expected_version: int | None,
    include_changes: bool,
) -> dict:
    current = ae_activate_project(args, reuse_revision=True)
    project_id = current.get("project_id")
    if project_id is None:
        if expected_version is None and isinstance(args, UpdateProjectArgs) and args.save_as is not None:
            return execute(args)
        raise _error("ae_unsaved_project")
    require_workspace_project_id(project_id, project_type="ae")
    if expected_version is None:
        raise AfterEffectsError("project_context_required", 409, "请根据 AE 工程快照规划编辑。", details={
            "project_id": project_id, "project_path": current["project_path"], "current_version": current["edit_version"],
            "context": {"kind": "snapshot", "project": current},
        })
    if current["edit_version"] != expected_version:
        raise _conflict(current, expected_version)
    target_args = args.model_copy(update={"project_id": project_id, "project_path": None})
    token = native_revision_guard.set(current.get("revision"))
    try:
        result = execute(target_args)
    except AfterEffectsError as error:
        if error.code != "ae_project_changed":
            raise
    else:
        if include_changes and (result_id := result.get("project_id")) is not None:
            changes = ae_projects.changes_since(result_id, expected_version if result_id == project_id else 0)
            if changes is not None:
                result["project_changes"] = changes["changes"]
        return result
    finally:
        native_revision_guard.reset(token)
    raise _conflict(ae_activate_project(args), expected_version)
