from pathlib import Path

from database.repositories import ae_projects, scripts
from database.repositories.project_catalog import registered_project_path
from exceptions import AfterEffectsError, PremiereError
from model.script import CreateScriptArgs, EditScriptItemArgs, ScriptDraft, ScriptItemDraft, ScriptItemPatch
from model.workspace import ProjectType
from service.workspace import require_workspace_project_type
from tools.runtime.operation_log import record_project_path
from utils.time import seconds_to_ticks

from .timing import item_duration_ticks, time_chapters


def _resolve_project_type(project_id: str) -> ProjectType:
    project_type = require_workspace_project_type(project_id)
    if project_type == "pr":
        record_project_path(registered_project_path(project_id))
        return "pr"
    path = ae_projects.get_project_path(project_id)
    if path is None:
        raise AfterEffectsError("ae_project_not_found", 404, "找不到指定的 AE 工程。")
    record_project_path(Path(path))
    return "ae"


def create_script(args: CreateScriptArgs) -> dict:
    """为当前工作间绑定的工程登记脚本及其章节。"""
    project_type = _resolve_project_type(args.project_id)
    return scripts.insert_script(args.project_id, args.name, time_chapters(args.chapters, args.timeline_id),
                                 project_type=project_type)


def create_project_script(project_id: str, draft: ScriptDraft, *, project_type: ProjectType) -> dict:
    return scripts.insert_script(project_id, draft.name, time_chapters(draft.chapters, draft.timeline_id),
                                 project_type=project_type, require_current=False)


def append_project_item(project_id: str, chapter_id: str, draft: ScriptItemDraft, *, project_type: ProjectType) -> dict:
    return scripts.append_script_item(project_id, chapter_id, draft.model_dump(), item_duration_ticks(draft),
                                      project_type=project_type)


def list_scripts(project_id: str, *, project_type: ProjectType = "pr") -> list[dict]:
    return scripts.list_scripts(project_id, project_type=project_type)


def get_script(project_id: str, script_id: str, *, project_type: ProjectType = "pr") -> dict | None:
    return scripts.get_script(project_id, script_id, project_type=project_type)


def update_script(project_id: str, script_id: str, draft: ScriptDraft, *, project_type: ProjectType = "pr") -> dict | None:
    """更新整份脚本，按新章节排序重新累加时间。"""
    return scripts.replace_script(project_id, script_id, draft.name, time_chapters(draft.chapters, draft.timeline_id),
                                    project_type=project_type)


def edit_script_item(args: EditScriptItemArgs) -> dict:
    """按 ID 更新单条脚本，必要时重新累加本条及后续时间。"""
    project_type = _resolve_project_type(args.project_id)
    return patch_project_item(args.project_id, args.script_item_id, args, project_type=project_type, require_current=True)


def patch_project_item(project_id: str, script_item_id: str, patch: ScriptItemPatch, *,
                       project_type: ProjectType, require_current: bool = False) -> dict:
    """修改指定工程的脚本条目并在提交后通知订阅者。"""
    duration_ticks = seconds_to_ticks(patch.duration_seconds) if patch.duration_seconds is not None else None
    if duration_ticks == 0:
        raise PremiereError("chapter_duration_too_short", 422, "条目时长不足一个 tick。")
    changes = patch.model_dump(include={"text", "type"}, exclude_none=True)
    changes.update(patch.model_dump(include={"scene_layout_id", "timeline_id"}, exclude_unset=True))
    return scripts.patch_script_item(project_id, script_item_id, changes, duration_ticks,
                                      project_type=project_type, require_current=require_current)


def delete_script(project_id: str, script_id: str, *, project_type: ProjectType = "pr") -> bool:
    return scripts.delete_script(project_id, script_id, project_type=project_type)
