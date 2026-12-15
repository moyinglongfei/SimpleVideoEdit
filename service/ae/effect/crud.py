from pathlib import Path

from database.repositories import ae_effects
from exceptions import AfterEffectsError
from model.ae_effect import (
    AddEffectArgs, ApplyPresetArgs, EffectArgs, AeReadEffectParametersArgs, AeReadEffectsArgs, ReadKeyframePropertiesArgs,
    ReadPresetsArgs, SetKeyframesArgs, UpdateEffectArgs,
)

from ..adapters.jsxAep.connection import read_script
from ..layer.crud import _run_layer_operation
from ..project.crud import _call, _error
from .easing import resolve_ease


_WRITE_JSX = read_script("property_write.jsx")
_PROJECT_FIELDS = {"project_id", "project_path", "comp_id"}


def ae_read_effects(args: AeReadEffectsArgs) -> dict:
    """同步 AE 已安装效果，或读取 SQLite 目录。"""
    result = {}
    if not args.cached:
        catalog = _call("read_effects", {}, timeout=15)
        items, version = catalog.get("effects"), catalog.get("ae_version")
        if not isinstance(version, str) or not isinstance(items, list) or not items or any(
            not isinstance(item, dict) or not isinstance(item.get("match_name"), str) or not item["match_name"]
            or not isinstance(item.get("display_name"), str) or not isinstance(item.get("category"), str)
            or (item.get("effect_version") is not None and not isinstance(item["effect_version"], str))
            for item in items
        ):
            raise AfterEffectsError("ae_effect_catalog_invalid", 502, "After Effects 返回的效果目录无效。")
        distinct = {item["match_name"]: item for item in items}
        result = {"ae_version": version, "synced_at": ae_effects.replace_effects(version, list(distinct.values()))}
    return {**result, "effects": ae_effects.list_effects(args.query)}


def _edit_effect(operation: str, args: AddEffectArgs | EffectArgs | AeReadEffectParametersArgs) -> dict:
    values = args.model_dump(exclude=_PROJECT_FIELDS, exclude_none=True)
    return _run_layer_operation("edit_effect", args, {**values, "operation": operation}, mutating=operation != "read",
                                shared_script=_WRITE_JSX)


def ae_read_effect_parameters(args: AeReadEffectParametersArgs) -> dict:
    return _edit_effect("read", args)


def add_effect(args: AddEffectArgs) -> dict:
    return _edit_effect("add", args)


def update_effect(args: UpdateEffectArgs) -> dict:
    return _edit_effect("update", args)


def delete_effect(args: EffectArgs) -> dict:
    return _edit_effect("delete", args)


def read_keyframe_properties(args: ReadKeyframePropertiesArgs) -> dict:
    values = args.model_dump(exclude=_PROJECT_FIELDS, exclude_none=True)
    return _run_layer_operation("read_keyframe_properties", args, values, mutating=False)


def ae_add_keyframes(args: SetKeyframesArgs) -> dict:
    """写入原生关键帧和插值，保存后同步工程版本。"""
    default = resolve_ease(args.ease) if args.ease is not None else None
    frames = []
    for index, frame in enumerate(args.keyframes):
        values = frame.model_dump(exclude={"curve", "ease"}, exclude_none=True)
        if "value" in frame.model_fields_set and frame.value is None:
            raise AfterEffectsError("ae_property_value_invalid", 422, "请省略 value 以保留原值，或指定有效的属性值。")
        if frame.curve is not None:
            values["segment"] = {"curve": frame.curve.model_dump()}
        elif frame.ease is not None:
            values["segment"] = resolve_ease(frame.ease)
        elif index + 1 < len(args.keyframes) and default is not None:
            values["segment"] = default
        frames.append(values)
    values = args.model_dump(exclude=_PROJECT_FIELDS | {"keyframes", "ease"})
    return _run_layer_operation("set_keyframes", args, {**values, "keyframes": frames}, shared_script=_WRITE_JSX)


def read_animation_presets(args: ReadPresetsArgs) -> dict:
    """列出 AE 的 .ffx 动画预设，可指定本地预设目录。"""
    if args.directory is not None:
        directory = Path(args.directory)
        if not directory.is_absolute() or not directory.is_dir():
            raise _error("ae_preset_not_found")
        candidates = [directory]
    else:
        candidates = [Path(path) for path in _call("read_preset_roots", {}, timeout=5)["directories"]]
    directories = sorted({path.resolve() for path in candidates if path.is_dir()})
    query = (args.query or "").casefold()
    paths = sorted({path for root in directories for path in root.rglob("*.ffx")
                    if path.is_file() and query in str(path.relative_to(root)).casefold()})
    return {"directories": [str(path) for path in directories], "total": len(paths),
            "presets": [{"name": path.stem, "path": str(path)} for path in paths[:args.limit]]}


def apply_animation_preset(args: ApplyPresetArgs) -> dict:
    path = Path(args.preset_path)
    if not path.is_absolute() or path.suffix.lower() != ".ffx" or not path.is_file():
        raise _error("ae_preset_not_found")
    values = args.model_dump(exclude=_PROJECT_FIELDS, exclude_none=True)
    values["preset_path"] = str(path.resolve())
    return _run_layer_operation("apply_animation_preset", args, values)
