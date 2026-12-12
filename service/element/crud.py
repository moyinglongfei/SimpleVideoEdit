import json
from pathlib import Path
from typing import Literal

from database.repositories.project_revisions import record_native_placement
from database.repositories.project_timeline import save_registered_element
from exceptions import PremiereError
from exceptions.premiere_tools import ELEMENT_FAILURES
from model.element import (
    PlaceAdjustmentLayerArgs, PlaceAudioArgs, PlaceImageArgs, PlaceSubtitleArgs, PlaceTextArgs, PlaceVideoArgs, RegisterElementArgs,
)
from service.project import autosave_project, changes_since, registered_project_path, version_conflict
from service.adapters.index import element_target, execute_element, prepare_native_placement
from tools.runtime.operation_log import record_project_path
from utils.file_names import FILE_EXTENSIONS


def register_element(args: RegisterElementArgs) -> dict:
    """登记已找到的素材，同时记录来源和分析。"""
    from core.workspace import require_workspace_project_id

    project_id = require_workspace_project_id(args.project_id)
    record_project_path(registered_project_path(project_id))
    path = None
    if args.path is not None:
        try:
            path = Path(args.path)
            if not path.is_absolute():
                raise ValueError("素材必须使用绝对路径")
            path = path.resolve()
            exists = path.is_file()
        except (OSError, ValueError, RuntimeError):
            raise PremiereError("invalid_media_path", 422, "请输入可用的本地素材绝对路径。") from None
        if not exists:
            raise PremiereError("media_file_not_found", 404, "找不到指定的素材文件。")

    data = args.model_dump(exclude={"project_id", "path", "element_id", "analysis_data"}, exclude_none=True)
    data["analysis_data_json"] = _encode_analysis_data(args.analysis_data)
    return save_registered_element(project_id, path=path, element_id=args.element_id, data=data)


def _encode_analysis_data(data: dict | None) -> str | None:
    if data is None:
        return None
    try:
        return json.dumps(data, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        raise PremiereError("invalid_analysis_data", 422, "结构化分析数据必须是合法的 JSON。") from None


def _place_native(args: PlaceTextArgs | PlaceSubtitleArgs, expected_version: int, action: str) -> dict:
    from core.workspace import require_workspace_project_id

    project_id = require_workspace_project_id(args.project_id)
    path = registered_project_path(project_id)
    record_project_path(path)
    revisions = changes_since(project_id, expected_version)
    if revisions is None or revisions["current_version"] != expected_version:
        raise version_conflict(project_id, expected_version)
    metadata = {"source": args.source, "analyze": args.analyze, "analysis_data_json": _encode_analysis_data(args.analysis_data)}
    with prepare_native_placement(path, project_id, args) as (placement, apply):
        version = record_native_placement(project_id, expected_version, action, placement, metadata, apply)
    return {"project_id": project_id, **placement, "saved": True, "edit_version": version}


def place_text(args: PlaceTextArgs, *, expected_version: int) -> dict:
    return _place_native(args, expected_version, "premiere_place_text")


def place_subtitle(args: PlaceSubtitleArgs, *, expected_version: int) -> dict:
    return _place_native(args, expected_version, "premiere_place_subtitle")


def place_adjustment_layer(args: PlaceAdjustmentLayerArgs) -> dict:
    """用 Pymiere 放置原生调整图层，并把素材元数据交给快照同步。"""
    metadata = {"source": args.source, "analyze": args.analyze, "analysis_data_json": _encode_analysis_data(args.analysis_data)}
    target = element_target(args)
    payload = args.model_dump(exclude={"source", "analyze", "analysis_data"})
    result = execute_element("place_adjustment_layer", {**payload, **target}, "clip_id")
    result["element_id"] = f"{result['project_id']}:item:{result['project_item_id']}"
    result["_element_metadata"] = {**metadata, "element_id": result["element_id"]}
    return autosave_project(target, result)


def _place_element(args: PlaceImageArgs | PlaceVideoArgs | PlaceAudioArgs, kind: Literal["image", "video", "audio"]) -> dict:
    """校验并放置指定类型的素材，应用属性后自动保存。"""
    media = Path(args.media_path).resolve()
    if media.suffix.lower() not in FILE_EXTENSIONS[kind] or not media.is_file():
        raise PremiereError("invalid_media", *ELEMENT_FAILURES["invalid_media"])

    target = element_target(args)
    payload = {**args.model_dump(), "media_path": str(media)}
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
