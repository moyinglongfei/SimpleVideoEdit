from pathlib import Path

from exceptions import PremiereError
from exceptions.premiere_tools import ELEMENT_FAILURES
from model.clip import (
    ClipEditArgs, CopyClipArgs, CutClipArgs, EditClipPropertiesArgs, MoveClipArgs, MoveClipTrackArgs, ReadClipArgs,
    SetClipSpeedArgs,
)
from service.pr.project import autosave_project, sync_project
from service.pr.adapters.index import element_target, execute_element
from service.pr.adapters.pymiere.connection import current_batch_edit
from service.pr.adapters.pymiere.elements import indexed_values
from service.pr.element.layout import layout_rectangle
from utils.file_names import file_type


def _edit_clip(operation: str, args: ClipEditArgs | MoveClipTrackArgs | EditClipPropertiesArgs) -> dict:
    track_type = "video" if isinstance(args, EditClipPropertiesArgs) else args.track_type
    target = element_target(args, args.clip_id, track_type=track_type, allow_internal=True)
    payload = {**args.model_dump(exclude={"layout"}), **target, "track_type": track_type}
    if isinstance(args, EditClipPropertiesArgs) and args.layout is not None:
        rectangle = layout_rectangle(args.layout, target["project_id"], target["sequence_id"])
        payload["layout_rectangle"] = rectangle.placement()
    if isinstance(args, SetClipSpeedArgs):
        payload["source_is_still"] = file_type(Path(target["source_path"] or "")) == "image"
    result = execute_element(operation, payload, "clip_id")
    if result.get("transition_changes"):
        result["transition_changes"] = indexed_values(result["transition_changes"])
    return result if result.get("mutation_error") or result.get("unchanged") else autosave_project(target, result)


def move_clip_to_track(args: MoveClipTrackArgs) -> dict:
    """将片段移到同类型轨道，保留原始时间位置和片段内容。"""
    return _edit_clip("move_clip_track", args)


def move_clip(args: MoveClipArgs) -> dict:
    """移动指定片段的时间轴起点。"""
    return _edit_clip("move_clip", args)


def cut_clip(args: CutClipArgs) -> dict:
    """按序列切点裁剪指定片段，并按要求保留结果。"""
    return _edit_clip("cut_clip", args)


def set_clip_speed(args: SetClipSpeedArgs) -> dict:
    """修改片段速度和时间轴时长，保留其素材范围。"""
    return _edit_clip("set_clip_speed", args)


def edit_clip_properties(args: EditClipPropertiesArgs) -> dict:
    """更新视频片段的静态画面属性。"""
    return _edit_clip("edit_clip_properties", args)


def copy_clip(args: CopyClipArgs) -> dict:
    """在目标轨道与时间复制单个 Premiere 片段。"""
    return _edit_clip("copy_clip", args)


def delete_clip(args: ClipEditArgs) -> dict:
    """删除指定片段并保留其它片段的时间位置。"""
    return _edit_clip("delete_clip", args)


def read_clip(args: ReadClipArgs) -> dict:
    """读取实际片段、来源与画面属性，同步工程版本。"""
    target = element_target(args, args.clip_id, track_type=args.track_type, allow_internal=True)
    result = execute_element("read_clip", {**args.model_dump(), **target}, "clip_id")
    snapshot = result.pop("_revision_snapshot", None)
    if snapshot is not None:
        result["edit_version"] = sync_project(snapshot)
    elif current_batch_edit() is None:
        raise PremiereError("clip_snapshot_failed", *ELEMENT_FAILURES["clip_snapshot_failed"])
    return result

