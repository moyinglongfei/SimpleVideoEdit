from pathlib import Path

from core.script_events import notify_scripts_changed
from database.repositories import ae_projects, scripts
from database.repositories.project_catalog import registered_project_path
from exceptions import AfterEffectsError, PremiereError
from model.script import CreateScriptArgs, EditScriptItemArgs, ScriptDraft, ScriptItemPatch
from model.workspace import ProjectType
from tools.runtime.operation_log import record_project_path
from utils.time import seconds_to_ticks

from .timing import time_chapters


def _resolve_project(project_id: str | None, project_type: ProjectType) -> str:
    from core.workspace import require_workspace_project_id

    project_id = require_workspace_project_id(project_id, project_type=project_type)
    if project_type == "pr":
        record_project_path(registered_project_path(project_id))
    else:
        path = ae_projects.get_project_path(project_id)
        if path is None:
            raise AfterEffectsError("ae_project_not_found", 404, "找不到指定的 AE 工程。")
        record_project_path(Path(path))
    return project_id


def create_script(args: CreateScriptArgs, *, project_type: ProjectType = "pr") -> dict:
    """为指定类型的工程登记脚本及其章节。"""
    project_id = _resolve_project(args.project_id, project_type)
    result = scripts.insert_script(project_id, args.name, time_chapters(args.chapters), project_type=project_type)
    notify_scripts_changed()
    return result


def list_scripts(project_id: str, *, project_type: ProjectType = "pr") -> list[dict]:
    return scripts.list_scripts(project_id, project_type=project_type)


def get_script(project_id: str, script_id: str, *, project_type: ProjectType = "pr") -> dict | None:
    return scripts.get_script(project_id, script_id, project_type=project_type)


def update_script(project_id: str, script_id: str, draft: ScriptDraft, *, project_type: ProjectType = "pr") -> dict | None:
    """更新整份脚本，按新章节排序重新累加时间。"""
    result = scripts.replace_script(project_id, script_id, draft.name, time_chapters(draft.chapters), project_type=project_type)
    if result is not None:
        notify_scripts_changed()
    return result


def edit_script_item(args: EditScriptItemArgs, *, project_type: ProjectType = "pr") -> dict:
    """按 ID 更新单条脚本，必要时重新累加本条及后续时间。"""
    project_id = _resolve_project(args.project_id, project_type)
    return patch_project_item(project_id, args.script_item_id, args, project_type=project_type, require_current=True)


def patch_project_item(project_id: str, script_item_id: str, patch: ScriptItemPatch, *,
                       project_type: ProjectType, require_current: bool = False) -> dict:
    """修改指定工程的脚本条目并在提交后通知订阅者。"""
    duration_ticks = seconds_to_ticks(patch.duration_seconds) if patch.duration_seconds is not None else None
    if duration_ticks == 0:
        raise PremiereError("chapter_duration_too_short", 422, "条目时长不足一个 tick。")
    changes = patch.model_dump(include={"text", "type", "audio_element_ids", "other_element_ids"}, exclude_none=True)
    result = scripts.patch_script_item(project_id, script_item_id, changes, duration_ticks,
                                      project_type=project_type, require_current=require_current)
    notify_scripts_changed()
    return result


def delete_script(project_id: str, script_id: str, *, project_type: ProjectType = "pr") -> bool:
    deleted = scripts.delete_script(project_id, script_id, project_type=project_type)
    if deleted:
        notify_scripts_changed()
    return deleted
