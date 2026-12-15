from pathlib import Path

from exceptions.premiere_tools import ELEMENT_FAILURES
from model.pr_element import ElementTargetArgs
from tools.runtime.operation_log import record_project_path

from .connection import current_batch_edit, evaluate
from .premiere import (
    CLIP_EDIT_SCRIPT, CLIP_SHARED_SCRIPT, CLIP_TARGET_SCRIPT, CLIP_TIMELINE_SCRIPT, ELEMENT_SCRIPT, QE_CLIP_SCRIPT,
)

QE_CLIP_OPERATIONS = {"add_clip_effect", "add_transition"}
TIMELINE_CLIP_OPERATIONS = {"move_clip", "move_clip_track", "cut_clip", "set_clip_speed", "copy_clip", "delete_clip"}


def execute_element(operation: str, payload: dict, result_key: str) -> dict:
    """执行元素 JSX 操作，为属性写入和放置启用工程版本校验。"""
    helpers = CLIP_TARGET_SCRIPT
    entry = ELEMENT_SCRIPT
    if operation in QE_CLIP_OPERATIONS:
        helpers += f"\n{CLIP_SHARED_SCRIPT}\n{QE_CLIP_SCRIPT}"
        entry = CLIP_EDIT_SCRIPT
    elif operation in TIMELINE_CLIP_OPERATIONS:
        helpers += f"\n{CLIP_SHARED_SCRIPT}\n{CLIP_TIMELINE_SCRIPT}"
        entry = CLIP_EDIT_SCRIPT
    script = f"(function () {{\n{helpers}\nreturn (\n{entry}\n);\n}})()"
    return evaluate(
        script, {**payload, "operation": operation}, result_key, ELEMENT_FAILURES,
        revision=operation in QE_CLIP_OPERATIONS or operation in TIMELINE_CLIP_OPERATIONS or
        operation in ("place", "place_adjustment_layer", "keyframes", "edit_clip_properties") or (
            operation in ("effect_parameters", "read_clip") and current_batch_edit() is None
        ),
    )


def element_target(
    args: ElementTargetArgs, clip_id: str | None = None, *, track_type: str = "video", allow_internal: bool = False,
) -> dict:
    """定位当前工程、序列和片段，并读取素材与代理路径。"""
    batch = current_batch_edit()
    sequence_id = args.sequence_id or (batch.sequence_id if batch is not None else None)
    key = f"{track_type}:{clip_id}"
    source = batch.clip_sources.get(key) if batch is not None and sequence_id == batch.sequence_id else None
    if batch is not None and sequence_id and (clip_id is None or source is not None and (allow_internal or not source.get("internal"))):
        target = {**batch.target, "sequence_id": sequence_id}
        if clip_id is not None and source is not None:
            target.update(source_path=source["source_path"], proxy_path=source["proxy_path"])
    else:
        target = execute_element("inspect", {
            "project_id": args.project_id, "sequence_id": sequence_id, "clip_id": clip_id,
            "track_type": track_type, "allow_internal": allow_internal,
        }, "project_id")
        if batch is not None and clip_id is not None and target["sequence_id"] == batch.sequence_id and "source_path" in target:
            batch.clip_sources[key] = dict(source_path=target["source_path"], proxy_path=target.get("proxy_path"),
                                           internal=not target["source_path"])
    record_project_path(Path(target["project_path"]))
    return target


def indexed_values(items: dict | list) -> list:
    """将 ExtendScript 使用数字键传回的集合还原为有序列表。"""
    return [items[key] for key in sorted(items, key=int)] if isinstance(items, dict) else items
