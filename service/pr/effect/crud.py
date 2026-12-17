from pathlib import Path

from pydantic import ValidationError

from exceptions import PremiereError
from exceptions.premiere_tools import EFFECT_CATALOG_FAILURES, ELEMENT_FAILURES
from model.pr_effect import (
    AddClipEffectArgs, AddKeyframesArgs, AddTransitionArgs, PremiereEffects, PrReadEffectParametersArgs, PrReadEffectsArgs,
)
from service.pr.adapters.index import element_target, evaluate, execute_element
from service.pr.adapters.pymiere.connection import current_batch_edit
from service.pr.adapters.pymiere.elements import indexed_values
from service.pr.adapters.pymiere.premiere import EFFECTS_SCRIPT
from service.pr.element.layout import LayoutRectangle, layout_rectangle
from service.pr.project import autosave_project, sync_project
from utils.file_names import file_type

from .repository import store_effects


def pr_read_effects(_: PrReadEffectsArgs) -> dict:
    """读取 Premiere 的效果目录，并在两份清单都通过校验后入库。"""
    result = evaluate(EFFECTS_SCRIPT, {}, "premiere_version", EFFECT_CATALOG_FAILURES, timeout=(1, 10))
    try:
        catalog = PremiereEffects.model_validate(result)
    except ValidationError as error:
        raise PremiereError("effect_catalog_invalid", *EFFECT_CATALOG_FAILURES["effect_catalog_invalid"]) from error

    video_effects = sorted(set(catalog.video_effects), key=lambda name: (name.casefold(), name))
    video_transitions = sorted(set(catalog.video_transitions), key=lambda name: (name.casefold(), name))
    synced_at = store_effects(catalog.premiere_version, video_effects, video_transitions)
    return {
        "premiere_version": catalog.premiere_version, "synced_at": synced_at,
        "video_effects": video_effects, "video_transitions": video_transitions,
    }


def pr_read_effect_parameters(args: PrReadEffectParametersArgs) -> dict:
    """读取当前片段的实际效果参数及关键帧，并同步工程版本。"""
    target = element_target(args, args.clip_id, track_type=args.track_type, allow_internal=True)
    result = execute_element("effect_parameters", {**args.model_dump(), **target}, "components")
    snapshot = result.pop("_revision_snapshot", None)
    if snapshot is None and current_batch_edit() is None:
        raise PremiereError("effect_parameter_snapshot_failed", *ELEMENT_FAILURES["effect_parameter_snapshot_failed"])
    if snapshot is not None:
        result["edit_version"] = sync_project(snapshot)
    result["components"] = indexed_values(result["components"])
    for component in result["components"]:
        component["parameters"] = indexed_values(component["parameters"])
        for parameter in component["parameters"]:
            if isinstance(parameter["value"], dict):
                parameter["value"] = indexed_values(parameter["value"])
            parameter["keyframes"] = indexed_values(parameter["keyframes"])
            for keyframe in parameter["keyframes"]:
                if isinstance(keyframe["value"], dict):
                    keyframe["value"] = indexed_values(keyframe["value"])
    return result


def add_clip_effect(args: AddClipEffectArgs) -> dict:
    """给指定片段添加 Premiere 效果，并返回新增的组件。"""
    target = element_target(args, args.clip_id, track_type=args.track_type, allow_internal=True)
    result = execute_element("add_clip_effect", {**args.model_dump(), **target}, "clip_id")
    return result if result.get("mutation_error") else autosave_project(target, result)


def add_transition(args: AddTransitionArgs) -> dict:
    """在两个片段的剪切点添加并验证转场。"""
    left = element_target(args, args.left_clip_id, track_type=args.track_type, allow_internal=True)
    right = element_target(args, args.right_clip_id, track_type=args.track_type, allow_internal=True)
    if any(left[key] != right[key] for key in ("project_id", "project_path", "sequence_id")):
        raise PremiereError("sequence_mismatch", *ELEMENT_FAILURES["sequence_mismatch"])
    result = execute_element("add_transition", {
        **args.model_dump(), **left, "clip_id": args.left_clip_id,
        "cut_frame": args.duration_frames // 2 if args.cut_frame is None else args.cut_frame,
        "right_source_path": right["source_path"], "right_proxy_path": right["proxy_path"],
        "left_is_still": file_type(Path(left["source_path"] or "")) == "image",
        "right_is_still": file_type(Path(right["source_path"] or "")) == "image",
    }, "project_id")
    return result if result.get("mutation_error") else autosave_project(left, result)


def pr_add_keyframes(args: AddKeyframesArgs) -> dict:
    """为片段的效果或图形图层参数写入关键帧并自动保存。"""
    target = element_target(args, args.clip_id, track_type=args.track_type, allow_internal=True)
    payload = {**args.model_dump(exclude={"keyframes": {"__all__": {"layout"}}}), **target}
    rectangles: dict[tuple[str, str], LayoutRectangle] = {}
    for keyframe, item in zip(args.keyframes, payload["keyframes"]):
        if (layout := keyframe.layout) is not None:
            key = (layout.script_item_id, layout.layout_id)
            if key not in rectangles:
                rectangles[key] = layout_rectangle(layout, target["project_id"], target["sequence_id"])
            rectangle = rectangles[key]
            item["value"] = rectangle.center
            payload["layout_frame"] = {"canvas_width": rectangle.canvas_width, "canvas_height": rectangle.canvas_height}
    result = execute_element("keyframes", payload, "clip_id")
    if result.get("mutation_error"):
        return result
    result["keyframes"] = indexed_values(result["keyframes"])
    for keyframe in result["keyframes"]:
        if isinstance(keyframe["value"], dict) and "x" not in keyframe["value"]:
            keyframe["value"] = indexed_values(keyframe["value"])
    return autosave_project(target, result)
