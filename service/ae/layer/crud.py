from database.connection import DatabaseError
from database.repositories.layers import get_composition_layers
from exceptions import AfterEffectsError
from model.layer import CopyLayerArgs, EditPathArgs, LayerArgs, MoveLayerArgs, PlaceLayerArgs, ReadLayerArgs, UpdateLayerArgs
from model.ae_project import SwitchCompositionArgs
from service.script.layout import ae_layout_position
from service.script.timing import resolve_placement

from ..adapters.jsxAep.connection import read_script
from ..project.crud import _call, _confirm_project, _error, _save_snapshot, _target_path, deferred_edit, workspace_project_args


_LAYER_JSX = read_script("layer_edit_common.jsx")
_PROPERTY_WRITE_JSX = read_script("property_write.jsx")


def _layer_details(comp_id: int, layers: list[dict], layer_id: int | None) -> dict:
    if layer_id is None:
        return {"comp_id": comp_id, "layers": layers}
    for layer in layers:
        if layer["layer_id"] == layer_id:
            details = {**layer, "comp_id": comp_id}
            details["layer_edit_version"] = details.pop("edit_version", None)
            return details
    raise _error("ae_layer_not_found")


def _run_layer_operation(
    script: str, args: SwitchCompositionArgs, values: dict, *, mutating: bool = True, shared_script: str = "",
) -> dict:
    if isinstance(args, PlaceLayerArgs) and (args.script_item_id is not None or args.layout is not None):
        args = workspace_project_args(args)
        assert args.project_id is not None
        if args.script_item_id is not None:
            values = {**values, **resolve_placement(args.project_id, args.script_item_id, args.comp_id, project_type="ae")}
        if args.layout is not None:
            values = {**values, "layout_position": ae_layout_position(args.layout, args.project_id, args.comp_id)}
    path = _target_path(args)
    result = _call(script, {**values, "comp_id": args.comp_id, "project_path": str(path) if path else None},
                   timeout=30, shared_script="\n".join((_LAYER_JSX, shared_script)))
    snapshot = result.pop("snapshot", None)
    comp_id = values.get("target_comp_id") or args.comp_id
    if mutating and deferred_edit.get() and result.get("deferred") is True:
        _confirm_project(result, path)
        if result.get("comp_id") != comp_id or type(result.get("layer_id")) is not int:
            raise AfterEffectsError("ae_result_invalid", 502, "After Effects 未确认图层编辑结果。")
        return result
    if (not isinstance(snapshot, dict) or result.get("comp_id") != comp_id
            or (mutating and type(result.get("layer_id")) is not int)):
        raise AfterEffectsError("ae_result_invalid", 502, "After Effects 未返回完整的图层状态。")
    actual = _confirm_project(snapshot, path)
    if mutating and (actual is None or type(result.get("saved")) is not bool):
        raise AfterEffectsError("ae_result_invalid", 502, "After Effects 未返回完整的工程保存状态。")
    if actual is not None:
        action = None
        if mutating:
            action = result.pop("action", None)
            if action is None:
                action = f"{values['operation']}_layer" if script == "edit_layer" else script
        snapshot = _save_snapshot(snapshot, actual, action=action)
    project_id = snapshot.get("project_id")
    compositions = {item["comp_id"]: item for item in snapshot["compositions"]}
    composition = compositions.get(comp_id)
    if composition is None:
        raise _error("ae_composition_not_found")
    layers = composition["layers"]
    if result.get("deleted"):
        if any(layer["layer_id"] == result["layer_id"] for layer in layers):
            raise AfterEffectsError("ae_result_invalid", 502, "After Effects 未确认指定图层已经删除。")
        details = {}
    else:
        details = _layer_details(comp_id, layers, result.get("layer_id"))
    precomposition_id = result.get("precomposition_id")
    if precomposition_id is not None:
        nested = compositions.get(precomposition_id)
        if nested is None or (details.get("source") or {}).get("comp_id") != precomposition_id:
            raise _error("ae_precompose_failed")
        result["precomposition"] = nested
    return {**result, **details, "project_id": project_id, "project_path": str(actual) if actual else None,
            "edit_version": snapshot.get("edit_version")}


def read_layer(args: ReadLayerArgs) -> dict:
    """读取合成的图层列表或指定图层。"""
    if args.cached:
        assert args.project_id is not None
        try:
            cached = get_composition_layers(args.project_id, args.comp_id)
        except DatabaseError as error:
            raise _error("ae_project_catalog_unavailable") from error
        if cached is None:
            raise _error("ae_composition_not_found")
        version, layers = cached
        return {"project_id": args.project_id, **_layer_details(args.comp_id, layers, args.layer_id), "edit_version": version}
    return _run_layer_operation("edit_layer", args, {"operation": "read", "layer_id": args.layer_id}, mutating=False)


def update_layer(args: UpdateLayerArgs) -> dict:
    """修改图层时序、变换、混合模式和图层关系。"""
    values = args.model_dump(exclude={"project_id", "project_path", "comp_id"}, exclude_none=True)
    for field in ("parent_layer_id", "track_matte_layer_id"):
        if field in args.model_fields_set:
            values[field] = getattr(args, field)
    return _run_layer_operation("edit_layer", args, {"operation": "update", **values})


def edit_path(args: EditPathArgs) -> dict:
    """写入蒙版或形状的贝塞尔路径，复用 AE 原生关键帧执行逻辑。"""
    values = args.model_dump(exclude={"project_id", "project_path", "comp_id"}, exclude_none=True)
    if args.keyframes is not None:
        return _run_layer_operation("set_keyframes", args, {**values, "shape_path_only": True}, shared_script=_PROPERTY_WRITE_JSX)
    return _run_layer_operation("edit_path", args, values, shared_script=_PROPERTY_WRITE_JSX)


def copy_layer(args: CopyLayerArgs) -> dict:
    """在原合成或目标合成内复制图层。"""
    values = args.model_dump(include={"layer_id", "target_comp_id", "target_index"}, exclude_none=True)
    return _run_layer_operation("edit_layer", args, {"operation": "copy", **values})


def move_layer(args: MoveLayerArgs) -> dict:
    """确认目标合成中的副本后移除原图层，并同步两个合成。"""
    values = args.model_dump(include={"layer_id", "target_comp_id", "target_index"}, exclude_none=True)
    return _run_layer_operation("edit_layer", args, {"operation": "move", **values})


def delete_layer(args: LayerArgs) -> dict:
    """按稳定 ID 移除指定图层并同步工程。"""
    return _run_layer_operation("edit_layer", args, {"operation": "delete", "layer_id": args.layer_id})
