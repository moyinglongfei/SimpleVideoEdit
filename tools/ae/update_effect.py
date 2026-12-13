from model.ae_effect import UpdateEffectArgs
from service.ae.effect import update_effect

NAME = "ae_update_effect"
DESCRIPTION = "按 effect_index 启停 AE 效果或更新静态参数值。参数使用该效果内的 parameter_path。"
INPUT_MODEL = UpdateEffectArgs
execute = update_effect
