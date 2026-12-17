from collections.abc import Callable

from service.workspace import require_workspace_project_id
from database.repositories import ae_projects
from exceptions import AfterEffectsError
from model.ae_project import AeReadProjectArgs, UpdateProjectArgs

from .crud import _error, ae_activate_project, native_revision_guard, ae_read_project


def _conflict(project: dict, expected: int) -> AfterEffectsError:
    changes = ae_projects.changes_since(project["project_id"], expected)
    return AfterEffectsError("version_conflict", 409, "AE 工程已变化，请根据最新内容重新规划。", details={
        **(changes or {}), "expected_version": expected, "project_path": project["project_path"],
    })


def execute_edit(
    execute: Callable[[AeReadProjectArgs], dict], args: AeReadProjectArgs, *, expected_version: int | None,
    include_changes: bool,
) -> dict:
    current = ae_activate_project(args)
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
    raise _conflict(ae_read_project(AeReadProjectArgs(project_path=current["project_path"])), expected_version)
