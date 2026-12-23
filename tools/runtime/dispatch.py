import logging
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from pydantic import BaseModel

from core.operations import Lane
from service.workspace import bind_current_workspace_project, get_current_workspace, require_workspace_project_id
from database.connection import DatabaseError
from exceptions import PremiereError, WorkspaceProjectNotFound
from exceptions.premiere_tools import READ_PROJECT_FAILURES, READ_PROJECT_PATH_MISMATCH
from model.clip import ReadClipArgs
from model.layer import ReadLayerArgs
from model.ae_project import AeCreateProjectArgs
from model.ae_project import AeReadProjectArgs
from model.ae_project import UpdateProjectArgs
from model.pr_effect import PrReadEffectParametersArgs
from model.pr_element import NativePlacementArgs
from model.pr_project import PrCreateProjectArgs, ExportSequenceArgs, ProjectArgs, PrReadProjectArgs
from model.sequence import PrCaptureFrameArgs, SwitchSequenceArgs
from model.tool import BatchToolArgs
from service.ae.project.crud import ae_activate_project
from service.ae.project.crud import ensure_project_open as ensure_ae_project_open
from service.ae.project.crud import workspace_project_args as ae_workspace_project_args
from service.ae.project.version import execute_edit as execute_ae_edit
from service.pr.adapters.index import backend_scope, get_active_project
from service.pr.adapters.pymiere.connection import guard_project
from service.pr.project import (
    pr_activate_project, changes_since, read_snapshot, refresh_project, registered_project_path, sync_project,
    version_conflict,
)
from service.pr.project.batch import BatchEditRun

from ..common import (
    analyze_audio, analyze_media, batch_adjust, create_script, download_media, edit_script_item,
    edit_script_item_layout, get_queue_status, import_project, list_operations, read_preference, read_prompt,
    read_script_item_layout, read_workspace, register_element, track_video,
)
from ..ae import add_effect as add_effect
from ..ae import add_keyframes as ae_add_keyframes
from ..ae import apply_animation_preset as apply_animation_preset
from ..ae import apply_puppet_pins as apply_puppet_pins
from ..ae import capture_frame as ae_capture_frame
from ..ae import export_composition as ae_export_composition
from ..ae import close_project as ae_close_project
from ..ae import copy_layer as copy_layer
from ..ae import create_composition as create_composition
from ..ae import create_project as ae_create_project
from ..ae import delete_project as delete_project
from ..ae import delete_layer as delete_layer
from ..ae import delete_effect as delete_effect
from ..ae import edit_path as edit_path
from ..ae import list_projects as list_projects
from ..ae import list_eases as list_eases
from ..ae import move_layer as move_layer
from ..ae import open_project as ae_open_project
from ..ae import place_element as place_element
from ..ae import place_mask as place_mask
from ..ae import place_precomposition as place_precomposition
from ..ae import precompose_layers as precompose_layers
from ..ae import quit_app as ae_quit_app
from ..ae import read_animation_presets as read_animation_presets
from ..ae import read_effect_parameters as ae_read_effect_parameters
from ..ae import read_effects as ae_read_effects
from ..ae import read_keyframe_properties as read_keyframe_properties
from ..ae import read_project as ae_read_project
from ..ae import read_layer as read_layer
from ..ae import save_project as ae_save_project
from ..ae import start_app as ae_start_app
from ..ae import switch_composition as switch_composition
from ..ae import update_project as update_project
from ..ae import update_effect as update_effect
from ..ae import update_layer as update_layer
from ..pr import (
    add_clip_effect, add_keyframes, add_transition, capture_frame, close_project, copy_clip, create_project,
    create_sequence, cut_clip, delete_clip, edit_clip_properties, export_sequence,
    move_clip, move_clip_to_track, open_project,
    organize_assets, place_adjustment_layer, place_audio, place_image, place_subtitle, place_text, place_video, read_clip, read_effect_parameters,
    quit_app, read_effects, read_project, restart_app, save_project, set_clip_speed, start_app, switch_project, switch_sequence,
)

from .batch import needs_initial_version

PR_TOOLS = {
    tool.NAME: tool
    for tool in (
        create_project, switch_project, read_project, read_effects, read_effect_parameters, create_sequence, switch_sequence, capture_frame, export_sequence,
        open_project, close_project, start_app, quit_app, restart_app,
        organize_assets, place_image, place_video, place_audio, read_clip, move_clip, move_clip_to_track, cut_clip, set_clip_speed,
        edit_clip_properties, copy_clip, delete_clip, add_keyframes, add_clip_effect, add_transition, save_project,
        place_text, place_subtitle, place_adjustment_layer,
    )
}
AE_TOOLS = {tool.NAME: tool for tool in (
    ae_start_app, ae_quit_app, ae_open_project, ae_close_project, ae_create_project,
    ae_read_project, list_projects, update_project, ae_save_project, delete_project,
    create_composition, switch_composition, ae_capture_frame, ae_export_composition, place_precomposition, precompose_layers,
    place_element, place_mask, edit_path, read_layer, update_layer, copy_layer, move_layer, delete_layer,
    ae_read_effects, ae_read_effect_parameters, add_effect, update_effect, delete_effect,
    read_animation_presets, apply_animation_preset, apply_puppet_pins,
    list_eases, read_keyframe_properties, ae_add_keyframes,
)}
COMMON_TOOLS = {tool.NAME: tool for tool in (
    create_script, edit_script_item,
    read_script_item_layout, edit_script_item_layout, get_queue_status, import_project, read_workspace, read_preference, read_prompt, list_operations, track_video,
    register_element, download_media, analyze_media, analyze_audio, batch_adjust,
)}
PR_BATCH_TOOLS = PR_TOOLS | {tool.NAME: tool for tool in (
    register_element, download_media, analyze_media, analyze_audio, create_script, edit_script_item, get_queue_status,
)}
TOOLS = PR_TOOLS | AE_TOOLS | COMMON_TOOLS


def tools_for_host(host: str = "all") -> dict:
    if host == "pr":
        return PR_TOOLS | COMMON_TOOLS
    if host == "ae":
        return AE_TOOLS | COMMON_TOOLS
    if host == "all":
        return TOOLS
    raise ValueError(f"Unsupported MCP host filter: {host}")


AE_PROJECT_EDITS = frozenset(tool.NAME for tool in (
    update_project, ae_save_project, create_composition, place_precomposition, precompose_layers,
    place_element, place_mask, edit_path, update_layer, copy_layer, move_layer, delete_layer,
    add_effect, update_effect, delete_effect, apply_animation_preset, apply_puppet_pins, ae_add_keyframes,
))
AE_BATCH_TOOLS = {name: AE_TOOLS[name] for name in AE_PROJECT_EDITS - {update_project.NAME, ae_save_project.NAME}}
_LOCAL_TOOLS = (set(COMMON_TOOLS) - {batch_adjust.NAME, import_project.NAME}) | {list_projects.NAME}
_LIFECYCLE_TOOLS = {close_project.NAME, start_app.NAME, quit_app.NAME, restart_app.NAME}
_SHORT_TIMEOUT_TOOLS = {
    "pr_read_project", "pr_read_effects", "pr_read_effect_parameters", "read_clip",
    "switch_project", "switch_sequence", capture_frame.NAME,
}
_logger = logging.getLogger(__name__)


def batch_needs_initial_version(arguments: dict) -> bool:
    return needs_initial_version(arguments.get("calls"), {name: tool.INPUT_MODEL for name, tool in PR_BATCH_TOOLS.items()})


def batch_uses_ae(arguments: dict) -> bool:
    calls = arguments.get("calls")
    return isinstance(calls, list) and any(isinstance(call, dict) and isinstance(call.get("name"), str)
                                           and call["name"] in AE_TOOLS for call in calls)


def tool_uses_premiere(name: str, arguments: dict) -> bool:
    """纯本地的批量工具也走本地执行通道。"""
    if name == batch_adjust.NAME:
        if batch_uses_ae(arguments):
            return False
        calls = arguments.get("calls")
        return isinstance(calls, list) and any(
            isinstance(call, dict) and isinstance(call.get("name"), str)
            and call["name"] in PR_TOOLS and call["name"] not in _LOCAL_TOOLS for call in calls
        )
    return name in PR_TOOLS and name not in _LOCAL_TOOLS


def tool_lane(name: str, arguments: dict) -> Lane:
    if name == import_project.NAME:
        raw_path = arguments.get("project_path")
        if isinstance(raw_path, str):
            suffix = Path(raw_path).suffix.lower()
            if suffix == ".aep":
                return "after_effects"
            if suffix == ".prproj":
                return "premiere"
        return "local"
    if name == batch_adjust.NAME and batch_uses_ae(arguments):
        return "after_effects"
    if name in _LOCAL_TOOLS:
        return "local"
    if name in {read_layer.NAME, ae_read_effects.NAME} and arguments.get("cached") is True:
        return "local"
    if name == ae_read_project.NAME and arguments.get("project_id") is not None:
        return "local"
    if name == list_eases.NAME or (name == read_animation_presets.NAME and arguments.get("directory") is not None):
        return "local"
    if name in AE_TOOLS:
        return "after_effects"
    return "premiere" if tool_uses_premiere(name, arguments) else "local"


def dispatch(
    name: str, arguments: BaseModel, *, expected_version: int | None = None, include_changes: bool = False,
    progress: Callable[[int, str | None], None] | None = None,
) -> dict:
    """在分配的执行通道内调用工具并同步结果。"""
    if name == import_project.NAME:
        return import_project.execute(arguments)
    if name in AE_TOOLS:
        return _dispatch_ae(name, arguments, expected_version=expected_version, include_changes=include_changes)
    if isinstance(arguments, BatchToolArgs):
        return batch_adjust.execute(
            arguments, expected_version=expected_version, include_changes=include_changes, progress=progress,
        )
    return dispatch_step(name, arguments, expected_version=expected_version, include_changes=include_changes)


def _dispatch_ae(name: str, arguments: BaseModel, *, expected_version: int | None, include_changes: bool) -> dict:
    handler = AE_TOOLS[name].execute
    if isinstance(arguments, AeCreateProjectArgs):
        result = handler(arguments)
        result["workspace_switched"] = False
        if arguments.switch_workspace:
            result["workspace"] = asdict(bind_current_workspace_project(result["project_id"], project_type="ae"))
            result["workspace_switched"] = True
        return result
    if name == ae_open_project.NAME:
        result = handler(arguments)
        result["workspace"] = asdict(bind_current_workspace_project(result["project_id"], project_type="ae"))
        return result
    if not isinstance(arguments, AeReadProjectArgs) or name == delete_project.NAME:
        return handler(arguments)

    workspace = get_current_workspace()
    selected_id = workspace.ae_project_id if workspace is not None else None
    explicit_target = arguments.project_id is not None or arguments.project_path is not None
    if name == ae_read_project.NAME and (explicit_target or selected_id is None):
        return handler(arguments)
    if name == ae_close_project.NAME and (explicit_target or selected_id is None):
        return handler(arguments)
    if not (isinstance(arguments, UpdateProjectArgs) and arguments.save_as is not None
            and selected_id is None and not explicit_target):
        arguments = ae_workspace_project_args(arguments)

    if name == ae_read_project.NAME:
        return ae_activate_project(arguments)
    if name in AE_PROJECT_EDITS:
        result = execute_ae_edit(handler, arguments, expected_version=expected_version, include_changes=include_changes)
        if name == update_project.NAME and result.get("project_id") != selected_id:
            result["workspace"] = asdict(bind_current_workspace_project(result["project_id"], project_type="ae"))
        return result
    if name != ae_close_project.NAME and not (isinstance(arguments, ReadLayerArgs) and arguments.cached):
        ensure_ae_project_open(arguments)
    return handler(arguments)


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
        target = pr_activate_project(registered_project_path(project_id), project_id)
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
    if name == "switch_project":
        result = handler(arguments)
        result["workspace"] = asdict(bind_current_workspace_project(result["project_id"]))
        return result
    target = None
    fingerprint = None
    if project_id is not None:
        project_path = registered_project_path(project_id)
        arguments = arguments.model_copy(update={"project_id": project_id})
        if isinstance(arguments, PrReadProjectArgs):
            if arguments.project_path is not None:
                requested_path = Path(arguments.project_path).resolve()
                if requested_path.suffix.lower() != ".prproj":
                    raise PremiereError("invalid_project_path", *READ_PROJECT_FAILURES["invalid_project_path"])
                if requested_path != project_path:
                    raise PremiereError("project_mismatch", *READ_PROJECT_PATH_MISMATCH)
            target = pr_activate_project(project_path, project_id)
            return handler(arguments.model_copy(update={"project_path": target["project_path"]}))
        if isinstance(arguments, (PrReadEffectParametersArgs, ReadClipArgs, SwitchSequenceArgs, PrCaptureFrameArgs, ExportSequenceArgs)):
            pr_activate_project(project_path, project_id)
            return handler(arguments)
        if expected_version is None:
            raise PremiereError("project_version_required", 422, "请携带用于计划本次编辑的工程版本。")
        target = pr_activate_project(project_path, project_id)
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
    if isinstance(arguments, PrCreateProjectArgs):
        result["workspace_switched"] = False
        if arguments.switch_workspace and result.get("saved") is True and "catalog_error" not in result:
            try:
                result["workspace"] = asdict(bind_current_workspace_project(result["project_id"]))
                result["workspace_switched"] = True
            except (WorkspaceProjectNotFound, OSError, DatabaseError):
                _logger.exception("已新建工程，但无法更新当前工作间")
                result["workspace_error"] = {"code": "workspace_update_failed", "message": "工程已创建，工作间切换失败。"}
    return result
