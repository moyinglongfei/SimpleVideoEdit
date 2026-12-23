from model.ae_effect import ApplyPuppetPinsArgs
from service.ae.effect import apply_puppet_pins

NAME = "apply_puppet_pins"
DESCRIPTION = (
    "按原合成像素坐标为 AE 图层绑定 1–8 颗操控位置图钉，自动转为同名预合成引用（非正方形合成补边为正方形）。"
    "positions 输入与 pins[].position 为原合成坐标，pins[].precomposition_position 为绑定坐标；"
    "用返回的 layer_id、effect_index 与 pins[].property_path 给钉打关键帧。"
)
INPUT_MODEL = ApplyPuppetPinsArgs
execute = apply_puppet_pins
