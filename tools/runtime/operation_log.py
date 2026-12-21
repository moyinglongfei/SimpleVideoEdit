import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from pydantic import BaseModel

from database.connection import DatabaseError
from database.models import Operation
from database.repositories.operation_log import insert_operation


_logger = logging.getLogger(__name__)
_current_operation: ContextVar[Operation | None] = ContextVar("operation_log", default=None)
LOGGED_ARGUMENTS = {
    "project_id", "sequence_id", "comp_id", "comp_name", "layer_id", "clip_id", "element_id", "project_item_id", "script_item_id", "force", "video_track", "audio_track",
    "placement_seconds", "start_seconds", "duration_seconds", "time_seconds", "times_seconds", "position", "scale_percent", "font_size", "fit_box",
    "rotation_degrees", "opacity_percent", "width", "height", "frame_rate", "expected_version", "switch_workspace",
    "property", "keyframes",
    "track_type", "effect_name", "component_index", "parameter_index", "component_match_name", "parameter_name",
    "target_track", "left_clip_id", "right_clip_id", "duration_frames", "cut_frame", "cut_seconds", "keep", "speed",
    "kind", "start_frame", "end_frame", "region", "resolution", "video_resolution", "image_max_dimension", "image_quality", "analyze_audio", "request_id",
    "source_comp_id", "target_comp_id", "target_index", "layer_ids", "parent_layer_id",
    "property_path", "ease", "effect_index", "match_name", "preset_path", "output_path", "export_range", "replace_existing",
    "render_template", "output_template", "render_settings", "output_settings",
}
_LAYER_EDIT_ARGUMENTS = {
    "name", "index", "in_point_seconds", "out_point_seconds", "start_time_seconds", "stretch_percent",
    "enabled", "three_d_layer", "audio_enabled", "locked", "solo", "shy", "parent_layer_id", "transform",
    "blending_mode", "track_matte_layer_id", "track_matte_type",
}


@contextmanager
def record_operation(action: str, *, persist: bool = True) -> Iterator[Operation]:
    """为当前操作建立上下文，并在结束时保存记录。"""
    operation = Operation(action=action)
    token = _current_operation.set(operation)
    try:
        yield operation
    finally:
        _current_operation.reset(token)
        if persist:
            try:
                insert_operation(operation)
            except (OSError, DatabaseError):
                _logger.exception("无法保存操作记录")


def record_project_path(project_path: Path) -> None:
    """给当前操作记录关联已确认的工程路径。"""
    operation = _current_operation.get()
    if operation is not None:
        operation.project_path = str(project_path)


def log_tool_arguments(operation: Operation, inputs: BaseModel, expected_version: int | None) -> None:
    operation.arguments = inputs.model_dump(include=LOGGED_ARGUMENTS, exclude_none=True, mode="json")
    if operation.action == "track_video":
        operation.arguments.update(inputs.model_dump(include={"media_path", "bidirectional", "max_missing_frames", "fit_curves", "tracking_method", "analyze_visibility", "visibility_region"}, mode="json", exclude_none=True))
    if operation.action == "update_layer":
        operation.arguments.update(inputs.model_dump(include=_LAYER_EDIT_ARGUMENTS, exclude_unset=True, mode="json"))
    if expected_version is not None:
        operation.arguments["expected_version"] = expected_version


def log_batch_steps(results: list[dict], skipped_count: int) -> None:
    operation = _current_operation.get()
    if operation is not None:
        operation.arguments["steps"] = [
            {"name": step["name"], "status": step["status"], "error_code": step.get("error", {}).get("code")}
            for step in results
        ]
        operation.arguments["skipped_count"] = skipped_count
        transition_changes = [
            {**change, "step_index": step["index"]}
            for step in results for change in step.get("result", {}).get("transition_changes", [])
        ]
        if transition_changes:
            operation.arguments["transition_changes"] = transition_changes


def log_tool_result(operation: Operation, result: dict) -> None:
    """记录独立工具和批量子工具的同一套结果状态。"""
    if operation.action == "download_media":
        for field in ("request_id", "attempts"):
            if field in result:
                operation.arguments[field] = result[field]
        if result.get("status"):
            operation.arguments["download_status"] = result["status"]
    if result.get("project_id") is not None:
        operation.arguments.setdefault("project_id", result["project_id"])
    if operation.action == "ae_export_composition":
        for field in ("output_template", "failed_attempts"):
            if field in result:
                operation.arguments[field] = result[field]
    if result.get("element_id") is not None:
        operation.arguments.setdefault("element_id", result["element_id"])
    if result.get("layer_id") is not None:
        operation.arguments.setdefault("layer_id", result["layer_id"])
    if result.get("script_id") is not None:
        operation.arguments.setdefault("script_id", result["script_id"])
    if "edit_version" in result:
        operation.arguments["edit_version"] = result["edit_version"]
    if result.get("transition_changes"):
        operation.arguments["transition_changes"] = result["transition_changes"]
    if result.get("saved") is False:
        operation.status = "save_failed"
        operation.error_code = result.get("save_error", {}).get("code", "project_save_failed")
    elif result.get("downloaded") is False:
        operation.status = "failed"
        operation.error_code = result["error"]["code"]
    elif result.get("mutation_error"):
        operation.status = "failed"
        operation.error_code = result["mutation_error"]
    elif result.get("organization_errors"):
        operation.status = "failed"
        operation.error_code = "asset_organization_partial"
    elif result.get("catalog_error"):
        operation.status = "failed"
        operation.error_code = result["catalog_error"]
    elif result.get("workspace_error"):
        operation.status = "failed"
        operation.error_code = result["workspace_error"]["code"]
    elif result.get("restore_error"):
        operation.status = "failed"
        operation.error_code = result["restore_error"]["code"]
    else:
        operation.status = "succeeded"
        operation.error_code = None
