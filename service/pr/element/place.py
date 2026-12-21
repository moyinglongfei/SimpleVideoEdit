from pathlib import Path
from typing import Literal

from database.repositories.pr_project_revisions import record_native_placement
from exceptions import PremiereError
from exceptions.premiere_tools import ELEMENT_FAILURES
from model.pr_element import (
    PlaceAdjustmentLayerArgs, PlaceAudioArgs, PlaceImageArgs, PlaceSubtitleArgs, PlaceTextArgs, PlaceVideoArgs,
)
from service.element.crud import encode_analysis_data
from service.preference import placement_font
from service.script.timing import resolve_placement
from service.workspace import require_workspace_project_id
from tools.runtime.operation_log import record_project_path
from utils.file_names import FILE_EXTENSIONS

from ..adapters.index import element_target, execute_element, prepare_native_placement
from ..project import autosave_project, changes_since, registered_project_path, version_conflict
from .layout import layout_rectangle


def _script_placement[T: (PlaceImageArgs, PlaceVideoArgs, PlaceAudioArgs, PlaceTextArgs, PlaceSubtitleArgs, PlaceAdjustmentLayerArgs)](args: T) -> T:
    if args.script_item_id is None:
        return args
    project_id = require_workspace_project_id(args.project_id)
    updates = resolve_placement(project_id, args.script_item_id, args.sequence_id, project_type="pr")
    return args.model_copy(update={"project_id": project_id, **updates})


def _place_native(args: PlaceTextArgs | PlaceSubtitleArgs, expected_version: int, action: str) -> dict:
    args = _script_placement(args)
    args = args.model_copy(update={"font_family": placement_font(args.text, args.font_family)})
    project_id = require_workspace_project_id(args.project_id)
    path = registered_project_path(project_id)
    record_project_path(path)
    revisions = changes_since(project_id, expected_version)
    if revisions is None or revisions["current_version"] != expected_version:
        raise version_conflict(project_id, expected_version)
    metadata = {"source": args.source, "analyze": args.analyze, "analysis_data_json": encode_analysis_data(args.analysis_data)}
    with prepare_native_placement(path, project_id, args) as (placement, apply):
        version = record_native_placement(project_id, expected_version, action, placement, metadata, apply)
    return {"project_id": project_id, **placement, "saved": True, "edit_version": version}


def place_text(args: PlaceTextArgs, *, expected_version: int) -> dict:
    return _place_native(args, expected_version, "place_text")


def place_subtitle(args: PlaceSubtitleArgs, *, expected_version: int) -> dict:
    return _place_native(args, expected_version, "place_subtitle")


def place_adjustment_layer(args: PlaceAdjustmentLayerArgs) -> dict:
    """用 Pymiere 放置原生调整图层，并把素材元数据交给快照同步。"""
    args = _script_placement(args)
    metadata = {"source": args.source, "analyze": args.analyze, "analysis_data_json": encode_analysis_data(args.analysis_data)}
    target = element_target(args)
    payload = args.model_dump(exclude={"source", "analyze", "analysis_data"})
    result = execute_element("place_adjustment_layer", {**payload, **target}, "clip_id")
    result["element_id"] = f"{result['project_id']}:item:{result['project_item_id']}"
    result["_element_metadata"] = {**metadata, "element_id": result["element_id"]}
    return autosave_project(target, result)


def _place_element(args: PlaceImageArgs | PlaceVideoArgs | PlaceAudioArgs, kind: Literal["image", "video", "audio"]) -> dict:
    """校验并放置指定类型的素材，应用属性后自动保存。"""
    args = _script_placement(args)
    media = Path(args.media_path).resolve()
    if media.suffix.lower() not in FILE_EXTENSIONS[kind] or not media.is_file():
        raise PremiereError("invalid_media", *ELEMENT_FAILURES["invalid_media"])

    target = element_target(args)
    payload = {**args.model_dump(exclude={"layout"}), "media_path": str(media)}
    if isinstance(args, (PlaceImageArgs, PlaceVideoArgs)) and args.layout is not None:
        rectangle = layout_rectangle(args.layout, target["project_id"], target["sequence_id"])
        payload["layout_rectangle"] = rectangle.placement()
    result = execute_element("place", {**payload, **target, "kind": kind}, "clip_id")
    if (element := result.get("_element")) is not None:
        element.update(kind=kind, placed=True)
    return autosave_project(target, result)


def place_image(args: PlaceImageArgs) -> dict:
    """放置图片工具主入口。"""
    return _place_element(args, "image")


def place_video(args: PlaceVideoArgs) -> dict:
    """放置视频及源音频的工具主入口。"""
    return _place_element(args, "video")


def place_audio(args: PlaceAudioArgs) -> dict:
    """放置音频工具主入口。"""
    return _place_element(args, "audio")
