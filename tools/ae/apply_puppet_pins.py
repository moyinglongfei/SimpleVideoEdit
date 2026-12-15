from model.ae_effect import ApplyPuppetPinsArgs
from service.ae.effect import apply_puppet_pins

NAME = "apply_puppet_pins"
DESCRIPTION = (
    "按原合成的像素坐标为指定 AE 图层创建 1 到 8 颗原生操控位置图钉。"
    "自动按绑定时的图层边界和图钉位置生成网格，mesh_bounds 返回含余量的合成像素边界 [左, 上, 右, 下]。"
    "无法可靠读取边界时使用整幅合成。"
    "调用会自动生成与原图层同名的预合成，原合成中的图层变为预合成引用。"
    "非正方形合成会以透明补边的正方形预合成绑定图钉。positions 输入和 pins[].position 返回仍使用原合成坐标。"
    "pins[].precomposition_position 使用绑定坐标，等于原合成坐标加 binding_offset。"
    "用返回的 layer_id、effect_index 和 pins[].property_path 为外层预合成图层上的钉添加关键帧。"
)
INPUT_MODEL = ApplyPuppetPinsArgs
execute = apply_puppet_pins
