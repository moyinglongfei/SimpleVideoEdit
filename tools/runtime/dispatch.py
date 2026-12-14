import logging
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from pydantic import BaseModel

from core.operations import Lane
from core.workspace import bind_current_workspace_project, get_current_workspace, require_workspace_project_id
from database.connection import DatabaseError
from exceptions import PremiereError, WorkspaceProjectNotFound
from exceptions.premiere_tools import READ_PROJECT_FAILURES, READ_PROJECT_PATH_MISMATCH
from model.clip import ReadClipArgs
from model.ae_layer import ReadLayerArgs as ReadAELayerArgs
from model.ae_project import CreateProjectArgs as CreateAEProjectArgs
from model.ae_project import ReadProjectArgs as ReadAEProjectArgs
from model.ae_project import UpdateProjectArgs as UpdateAEProjectArgs
from model.effect import ReadEffectParametersArgs
from model.element import NativePlacementArgs
from model.pr_project import CreateProjectArgs, ProjectArgs, ReadProjectArgs
from model.sequence import CaptureFrameArgs, SwitchSequenceArgs
from model.tool import BatchToolArgs
from service.ae.project.crud import activate_project as activate_ae_project
from service.ae.project.crud import ensure_project_open as ensure_ae_project_open
from service.ae.project.crud import workspace_project_args as ae_workspace_project_args
from service.ae.project.version import execute_edit as execute_ae_edit
from service.pr.adapters.index import backend_scope, get_active_project
from service.pr.adapters.pymiere.connection import guard_project
from service.pr.project import (
    activate_project, changes_since, read_snapshot, refresh_project, registered_project_path, sync_project,
    version_conflict,
)

from ..ae import add_effect as ae_add_effect
from ..ae import add_keyframes as ae_add_keyframes
from ..ae import apply_animation_preset as ae_apply_animation_preset
from ..ae import apply_puppet_pins as ae_apply_puppet_pins
from ..ae import capture_frame as ae_capture_frame
from ..ae import close_project as ae_close_project
from ..ae import copy_layer as ae_copy_layer
from ..ae import create_composition as ae_create_composition
from ..ae import create_project as ae_create_project
from ..ae import create_script as ae_create_script
from ..ae import delete_project as ae_delete_project
from ..ae import delete_layer as ae_delete_layer
from ..ae import delete_effect as ae_delete_effect
from ..ae import edit_script_item as ae_edit_script_item
from ..ae import list_projects as ae_list_projects
from ..ae import list_eases as ae_list_eases
from ..ae import move_layer as ae_move_layer
from ..ae import open_project as ae_open_project
from ..ae import place_element as ae_place_element
from ..ae import place_precomposition as ae_place_precomposition
from ..ae import precompose_layers as ae_precompose_layers
from ..ae import quit_app as ae_quit_app
from ..ae import read_animation_presets as ae_read_animation_presets
from ..ae import read_effect_parameters as ae_read_effect_parameters
from ..ae import read_effects as ae_read_effects
from ..ae import read_keyframe_properties as ae_read_keyframe_properties
from ..ae import read_project as ae_read_project
from ..ae import read_layer as ae_read_layer
from ..ae import save_project as ae_save_project
from ..ae import start_app as ae_start_app
from ..ae import switch_composition as ae_switch_composition
from ..ae import update_project as ae_update_project
from ..ae import update_effect as ae_update_effect
from ..ae import update_layer as ae_update_layer
from ..pr import (
    add_clip_effect, add_keyframes, add_transition, analyze_audio, analyze_media, batch_adjust, capture_frame, close_project, copy_clip, create_project,
    create_script, create_sequence, cut_clip, delete_clip, download_media, edit_clip_properties, edit_script_item, get_queue_status,
    move_clip, move_clip_to_track, open_project,
    organize_assets, place_adjustment_layer, place_audio, place_image, place_subtitle, place_text, place_video, read_clip, read_effect_parameters,
    quit_app, read_effects, read_project, register_element, restart_app, save_project, set_clip_speed, start_app, switch_project, switch_sequence,
)

from .batch import BatchEditRun, needs_initial_version

PR_TOOLS = {
    tool.NAME: tool
    for tool in (
        create_project, switch_project, read_project, read_effects, read_effect_parameters, create_sequence, switch_sequence, capture_frame, get_queue_status,
        open_project, close_project, start_app, quit_app, restart_app,
        organize_assets, place_image, place_video, place_audio, read_clip, move_clip, move_clip_to_track, cut_clip, set_clip_speed,
        edit_clip_properties, copy_clip, delete_clip, add_keyframes, add_clip_effect, add_transition, save_project,
        register_element, download_media, analyze_media, analyze_audio, create_script, edit_script_item, place_text, place_subtitle, place_adjustment_layer, batch_adjust,
    )
}
AE_TOOLS = {tool.NAME: tool for tool in (
    ae_start_app, ae_quit_app, ae_open_project, ae_close_project, ae_create_project,
    ae_read_project, ae_list_projects, ae_update_project, ae_save_project, ae_delete_project,
    ae_create_script, ae_edit_script_item,
    ae_create_composition, ae_switch_composition, ae_capture_frame, ae_place_precomposition, ae_precompose_layers,
    ae_place_element, ae_read_layer, ae_update_layer, ae_copy_layer, ae_move_layer, ae_delete_layer,
    ae_read_effects, ae_read_effect_parameters, ae_add_effect, ae_update_effect, ae_delete_effect,
    ae_read_animation_presets, ae_apply_animation_preset, ae_apply_puppet_pins,
    ae_list_eases, ae_read_keyframe_properties, ae_add_keyframes,
)}
TOOLS = PR_TOOLS | AE_TOOLS
AE_PROJECT_EDITS = frozenset(tool.NAME for tool in (
    ae_update_project, ae_save_project, ae_create_composition, ae_place_precomposition, ae_precompose_layers,
    ae_place_element, ae_update_layer, ae_copy_layer, ae_move_layer, ae_delete_layer,
    ae_add_effect, ae_update_effect, ae_delete_effect, ae_apply_animation_preset, ae_apply_puppet_pins, ae_add_keyframes,
))
_LOCAL_TOOLS = {analyze_audio.NAME, analyze_media.NAME, download_media.NAME, create_script.NAME,
                edit_script_item.NAME, ae_create_script.NAME, ae_edit_script_item.NAME, ae_list_projects.NAME,
                register_element.NAME, get_queue_status.NAME}
_LIFECYCLE_TOOLS = {close_project.NAME, start_app.NAME, quit_app.NAME, restart_app.NAME}
_SHORT_TIMEOUT_TOOLS = {
    "premiere_read_project", "premiere_read_effects", "premiere_read_effect_parameters", "premiere_read_clip",
    "premiere_switch_project", "premiere_switch_sequence", capture_frame.NAME,
}
_logger = logging.getLogger(__name__)


def batch_needs_initial_version(arguments: dict) -> bool:
    return needs_initial_version(arguments.get("calls"), {name: tool.INPUT_MODEL for name, tool in PR_TOOLS.items()})


def tool_uses_premiere(name: str, arguments: dict) -> bool:
    """纯本地的批量工具也走本地执行通道。"""
    if name == batch_adjust.NAME:
        calls = arguments.get("calls")
        return isinstance(calls, list) and any(
            isinstance(call, dict) and isinstance(call.get("name"), str)
            and call["name"] in PR_TOOLS and call["name"] not in _LOCAL_TOOLS for call in calls
        )
    return name in PR_TOOLS and name not in _LOCAL_TOOLS


def tool_lane(name: str, arguments: dict) -> Lane:
    if name in _LOCAL_TOOLS:
        return "local"
    if name in {ae_read_layer.NAME, ae_read_effects.NAME} and arguments.get("cached") is True:
        return "local"
    if name == ae_read_project.NAME and arguments.get("project_id") is not None:
        return "local"
    if name == ae_list_eases.NAME or (name == ae_read_animation_presets.NAME and arguments.get("directory") is not None):
        return "local"
    if name in AE_TOOLS:
        return "after_effects"
    return "premiere" if tool_uses_premiere(name, arguments) else "local"


def dispatch(
    name: str, arguments: BaseModel, *, expected_version: int | None = None, include_changes: bool = False,
    progress: Callable[[int, str | None], None] | None = None,
) -> dict:
    """在分配的执行通道内调用工具并同步结果。"""
    if name in AE_TOOLS:
        return _dispatch_ae(name, arguments, expected_version=expected_version, include_changes=include_changes)
    if isinstance(arguments, BatchToolArgs):
        return batch_adjust.execute(
            arguments, expected_version=expected_version, include_changes=include_changes, progress=progress,
        )
    return dispatch_step(name, arguments, expected_version=expected_version, include_changes=include_changes)


def _dispatch_ae(name: str, arguments: BaseModel, *, expected_version: int | None, include_changes: bool) -> dict:
    handler = AE_TOOLS[name].execute
    if isinstance(arguments, CreateAEProjectArgs):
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
    if not isinstance(arguments, ReadAEProjectArgs) or name == ae_delete_project.NAME:
        return handler(arguments)

    workspace = get_current_workspace()
    selected_id = workspace.ae_project_id if workspace is not None else None
    explicit_target = arguments.project_id is not None or arguments.project_path is not None
    if name == ae_read_project.NAME and (explicit_target or selected_id is None):
        return handler(arguments)
    if name == ae_close_project.NAME and (explicit_target or selected_id is None):
        return handler(arguments)
    if not (isinstance(arguments, UpdateAEProjectArgs) and arguments.save_as is not None
            and selected_id is None and not explicit_target):
        arguments = ae_workspace_project_args(arguments)

    if name == ae_read_project.NAME:
        return activate_ae_project(arguments)
    if name in AE_PROJECT_EDITS:
        result = execute_ae_edit(handler, arguments, expected_version=expected_version, include_changes=include_changes)
        if name == ae_update_project.NAME and result.get("project_id") != selected_id:
            result["workspace"] = asdict(bind_current_workspace_project(result["project_id"], project_type="ae"))
        return result
    if name != ae_close_project.NAME and not (isinstance(arguments, ReadAELayerArgs) and arguments.cached):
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
