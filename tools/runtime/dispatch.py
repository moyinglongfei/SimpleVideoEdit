import logging
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from pydantic import BaseModel

from core.workspace import bind_current_workspace_project, require_workspace_project_id
from database.connection import DatabaseError
from exceptions import PremiereError, WorkspaceProjectNotFound
from exceptions.premiere_tools import READ_PROJECT_FAILURES, READ_PROJECT_PATH_MISMATCH
from model.clip import ReadClipArgs
from model.effect import ReadEffectParametersArgs
from model.element import NativePlacementArgs
from model.project import CreateProjectArgs, ProjectArgs, ReadProjectArgs
from model.sequence import CaptureFrameArgs, SwitchSequenceArgs
from model.tool import BatchToolArgs
from service.adapters.index import backend_scope, get_active_project
from service.adapters.pymiere.connection import guard_project
from service.project import (
    activate_project, changes_since, read_snapshot, refresh_project, registered_project_path, sync_project,
    version_conflict,
)

from .. import (
    add_clip_effect, add_keyframes, add_transition, analyze_audio, analyze_media, batch_adjust, capture_frame, close_project, copy_clip, create_project,
    create_script, create_sequence, cut_clip, delete_clip, download_media, edit_clip_properties, edit_script_item, get_queue_status,
    move_clip, move_clip_to_track, open_project,
    organize_assets, place_adjustment_layer, place_audio, place_image, place_subtitle, place_text, place_video, read_clip, read_effect_parameters,
    quit_app, read_effects, read_project, register_element, restart_app, save_project, set_clip_speed, start_app, switch_project, switch_sequence,
)

from .batch import BatchEditRun, needs_initial_version

TOOLS = {
    tool.NAME: tool
    for tool in (
        create_project, switch_project, read_project, read_effects, read_effect_parameters, create_sequence, switch_sequence, capture_frame, get_queue_status,
        open_project, close_project, start_app, quit_app, restart_app,
        organize_assets, place_image, place_video, place_audio, read_clip, move_clip, move_clip_to_track, cut_clip, set_clip_speed,
        edit_clip_properties, copy_clip, delete_clip, add_keyframes, add_clip_effect, add_transition, save_project,
        register_element, download_media, analyze_media, analyze_audio, create_script, edit_script_item, place_text, place_subtitle, place_adjustment_layer, batch_adjust,
    )
}
_LOCAL_TOOLS = {analyze_audio.NAME, analyze_media.NAME, download_media.NAME, create_script.NAME,
                edit_script_item.NAME, register_element.NAME, get_queue_status.NAME}
_LIFECYCLE_TOOLS = {close_project.NAME, start_app.NAME, quit_app.NAME, restart_app.NAME}
_SHORT_TIMEOUT_TOOLS = {
    "premiere_read_project", "premiere_read_effects", "premiere_read_effect_parameters", "premiere_read_clip",
    "premiere_switch_project", "premiere_switch_sequence", capture_frame.NAME,
}
_logger = logging.getLogger(__name__)


def batch_needs_initial_version(arguments: dict) -> bool:
    return needs_initial_version(arguments.get("calls"), {name: tool.INPUT_MODEL for name, tool in TOOLS.items()})


def tool_uses_premiere(name: str, arguments: dict) -> bool:
    """纯本地的批量工具也走本地执行通道。"""
    if name == batch_adjust.NAME:
        calls = arguments.get("calls")
        return isinstance(calls, list) and any(
            isinstance(call, dict) and isinstance(call.get("name"), str)
            and call["name"] in TOOLS and call["name"] not in _LOCAL_TOOLS for call in calls
        )
    return name in TOOLS and name not in _LOCAL_TOOLS


def dispatch(
    name: str, arguments: BaseModel, *, expected_version: int | None = None, include_changes: bool = False,
    progress: Callable[[int, str | None], None] | None = None,
) -> dict:
    """在分配的执行通道内调用工具并同步结果。"""
    if isinstance(arguments, BatchToolArgs):
        return batch_adjust.execute(
            arguments, expected_version=expected_version, include_changes=include_changes, progress=progress,
        )
    return dispatch_step(name, arguments, expected_version=expected_version, include_changes=include_changes)


def dispatch_step(
    name: str, arguments: BaseModel, *, expected_version: int | None, include_changes: bool,
) -> dict:
    if name in _LOCAL_TOOLS:
        return TOOLS[name].execute(arguments)
    if name == open_project.NAME:
        result = open_project.execute(arguments)
        result["workspace"] = asdict(bind_current_workspace_project(result["project_id"]))
        return result
    if name in _LIFECYCLE_TOOLS:
        return TOOLS[name].execute(arguments)
    if isinstance(arguments, NativePlacementArgs):
        if expected_version is None:
            raise PremiereError("project_version_required", 422, "请携带用于计划本次编辑的工程版本。")
        result = TOOLS[name].execute(arguments, expected_version=expected_version)
        if include_changes:
            revisions = changes_since(result["project_id"], expected_version)
            if revisions is not None:
                result["project_changes"] = revisions["changes"]
        return result
    project_id = require_workspace_project_id(arguments.project_id) if isinstance(arguments, ProjectArgs) else None
    timeout = (1, 4) if name in _SHORT_TIMEOUT_TOOLS else None
    with backend_scope(timeout=timeout):
        return _execute_tool(
            name, arguments, project_id=project_id, expected_version=expected_version, include_changes=include_changes,
        )


def start_batch_edit(project_id: str, expected_version: int) -> BatchEditRun:
    """定位工程并核对这一组连续编辑使用的版本。"""
    with backend_scope(timeout=(1, 4)):
        target = activate_project(registered_project_path(project_id), project_id)
        current = refresh_project(target, include_clip_sources=True)
    if current["edit_version"] != expected_version:
        raise version_conflict(project_id, expected_version)
    return BatchEditRun(target, current, lambda name, inputs: TOOLS[name].execute(inputs), version_conflict)


def _execute_tool(
    name: str, arguments: BaseModel, *, project_id: str | None,
    expected_version: int | None, include_changes: bool,
) -> dict:
    """调用业务服务并同步工具结果。"""
    handler = TOOLS[name].execute
    if name == "premiere_switch_project":
        result = handler(arguments)
        result["workspace"] = asdict(bind_current_workspace_project(result["project_id"]))
        return result
    target = None
    fingerprint = None
    if project_id is not None:
        project_path = registered_project_path(project_id)
        arguments = arguments.model_copy(update={"project_id": project_id})
        if isinstance(arguments, ReadProjectArgs):
            if arguments.project_path is not None:
                requested_path = Path(arguments.project_path).resolve()
                if requested_path.suffix.lower() != ".prproj":
                    raise PremiereError("invalid_project_path", *READ_PROJECT_FAILURES["invalid_project_path"])
                if requested_path != project_path:
                    raise PremiereError("project_mismatch", *READ_PROJECT_PATH_MISMATCH)
            target = activate_project(project_path, project_id)
            return handler(arguments.model_copy(update={"project_path": target["project_path"]}))
        if isinstance(arguments, (ReadEffectParametersArgs, ReadClipArgs, SwitchSequenceArgs, CaptureFrameArgs)):
            activate_project(project_path, project_id)
            return handler(arguments)
        if expected_version is None:
            raise PremiereError("project_version_required", 422, "请携带用于计划本次编辑的工程版本。")
        target = activate_project(project_path, project_id)
        current = refresh_project(target)
        if expected_version != current["edit_version"]:
            raise version_conflict(project_id, expected_version)
        fingerprint = current["fingerprint"]
    try:
        with guard_project(fingerprint):
            result = handler(arguments)
    except PremiereError as error:
        if error.code == "project_changed" and target is not None and project_id is not None and expected_version is not None:
            refresh_project(target)
            raise version_conflict(project_id, expected_version) from error
        raise

    result.pop("_element", None)
    metadata = result.pop("_element_metadata", None)
    snapshot = result.pop("_revision_snapshot", None)
    if result.get("project_id"):
        try:
            if snapshot is None:
                snapshot = read_snapshot(get_active_project(result["project_id"]))["snapshot"]
            result["edit_version"] = sync_project(
                snapshot, action=name, saved=result.get("saved") is True,
                record_unchanged=not (result.get("mutation_error") or result.get("unchanged")),
                **({"element_metadata": [metadata]} if metadata is not None else {}),
            )
            if include_changes and expected_version is not None:
                revisions = changes_since(result["project_id"], expected_version)
                if revisions is not None:
                    result["project_changes"] = revisions["changes"]
        except (PremiereError, OSError, DatabaseError):
            _logger.exception("无法保存当前工程版本")
            result["catalog_error"] = "project_catalog_write_failed"
    if isinstance(arguments, CreateProjectArgs):
        result["workspace_switched"] = False
        if arguments.switch_workspace and result.get("saved") is True and "catalog_error" not in result:
            try:
                result["workspace"] = asdict(bind_current_workspace_project(result["project_id"]))
                result["workspace_switched"] = True
            except (WorkspaceProjectNotFound, OSError, DatabaseError):
                _logger.exception("已新建工程，但无法更新当前工作间")
                result["workspace_error"] = {"code": "workspace_update_failed", "message": "工程已创建，工作间切换失败。"}
    return result
