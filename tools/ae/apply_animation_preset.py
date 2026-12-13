from model.ae_effect import ApplyPresetArgs
from service.ae.effect import apply_animation_preset

NAME = "ae_apply_animation_preset"
DESCRIPTION = "应用 AE 动画预设 .ffx 到指定图层，可指定合成时间。"
INPUT_MODEL = ApplyPresetArgs
execute = apply_animation_preset
