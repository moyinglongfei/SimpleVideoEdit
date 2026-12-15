from math import ceil, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from model.ae_effect import ApplyPuppetPinsArgs
from utils.media_cache import media_cache_directory

from ...adapters.jsxAep.connection import read_script
from ...layer.crud import _LAYER_JSX, _run_layer_operation
from ...project.crud import _call, _error, _target_path
from .preset import build_preset


_PUPPET_JSX = read_script("puppet_pin_common.jsx")


def apply_puppet_pins(args: ApplyPuppetPinsArgs) -> dict:
    """为目标画面建立同名预合成及可继续添加关键帧的原生图钉。"""
    project = _target_path(args)
    geometry = _call(
        "puppet_pin_target",
        {"project_path": str(project) if project else None, "comp_id": args.comp_id, "layer_id": args.layer_id},
        shared_script="\n".join((_LAYER_JSX, _PUPPET_JSX)),
    )
    width, height = geometry.get("width"), geometry.get("height")
    if type(width) is not int or type(height) is not int or min(width, height) <= 0:
        raise _error("ae_puppet_binding_failed")
    if any(not (0 <= x <= width and 0 <= y <= height) for x, y in args.positions):
        raise _error("ae_puppet_positions_outside")

    measured = geometry.get("bounds")
    if (isinstance(measured, list) and len(measured) == 4
            and all(type(value) in (int, float) and isfinite(value) for value in measured)
            and 0 <= measured[0] < measured[2] <= width and 0 <= measured[1] < measured[3] <= height):
        left, top, right, bottom = measured
    else:
        left, top, right, bottom = 0, 0, width, height
    xs, ys = zip(*args.positions, strict=True)
    left, top = min(left, *xs), min(top, *ys)
    right, bottom = max(right, *xs), max(bottom, *ys)
    expansion = max(4, ceil(max(right - left, bottom - top) * 3 / 1920))
    padding = max(8, expansion * 1.5)
    bounds = (left - padding, top - padding, right + padding, bottom + padding)
    # Keep both FFX normalization bases equivalent when AE changes Puppet engines.
    side = max(width, height)
    offset_x, offset_y = (side - width) // 2, (side - height) // 2
    binding_positions = [(x + offset_x, y + offset_y) for x, y in args.positions]
    binding_bounds = (bounds[0] + offset_x, bounds[1] + offset_y, bounds[2] + offset_x, bounds[3] + offset_y)

    template = Path(__file__).with_name(f"puppet_{args.pin_count:02d}.ffx")
    with TemporaryDirectory(
        dir=media_cache_directory("puppet"), prefix="preset-", ignore_cleanup_errors=True,
    ) as directory:
        path = Path(directory) / template.name
        build_preset(template, path, (side, side), binding_positions, binding_bounds)
        return _run_layer_operation("apply_puppet_pins", args, {
            "layer_id": args.layer_id, "preset_path": str(path), "positions": args.positions,
            "width": width, "height": height, "expansion": expansion, "mesh_bounds": bounds,
            "binding_size": side, "binding_offset": [offset_x, offset_y],
        }, shared_script=_PUPPET_JSX)


__all__ = ["apply_puppet_pins"]
