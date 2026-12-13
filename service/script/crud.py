from database.repositories import scripts
from database.repositories.project_catalog import registered_project_path
from exceptions import PremiereError
from model.script import CreateScriptArgs, EditScriptItemArgs, ScriptDraft
from tools.runtime.operation_log import record_project_path
from utils.time import seconds_to_ticks

from .timing import time_chapters


def create_script(args: CreateScriptArgs) -> dict:
    """在当前工作间工程中登记一份脚本及其章节。"""
    from core.workspace import require_workspace_project_id

    project_id = require_workspace_project_id(args.project_id)
    record_project_path(registered_project_path(project_id))
    return scripts.insert_script(project_id, args.name, time_chapters(args.chapters))


def list_scripts(project_id: str) -> list[dict]:
    return scripts.list_scripts(project_id)


def get_script(project_id: str, script_id: str) -> dict | None:
    return scripts.get_script(project_id, script_id)


def update_script(project_id: str, script_id: str, draft: ScriptDraft) -> dict | None:
    """更新整份脚本，按新章节排序重新累加时间。"""
    return scripts.replace_script(project_id, script_id, draft.name, time_chapters(draft.chapters))


def edit_script_item(args: EditScriptItemArgs) -> dict:
    """按 ID 更新单条脚本，必要时重新累加本条及后续时间。"""
    from core.workspace import require_workspace_project_id

    project_id = require_workspace_project_id(args.project_id)
    record_project_path(registered_project_path(project_id))
    duration_ticks = seconds_to_ticks(args.duration_seconds) if args.duration_seconds is not None else None
    if duration_ticks == 0:
        raise PremiereError("chapter_duration_too_short", 422, "条目时长不足一个 tick。")
    changes = args.model_dump(include={"text", "audio_element_ids", "other_element_ids"}, exclude_none=True)
    return scripts.patch_script_item(project_id, args.script_item_id, changes, duration_ticks)


def delete_script(project_id: str, script_id: str) -> bool:
    return scripts.delete_script(project_id, script_id)
