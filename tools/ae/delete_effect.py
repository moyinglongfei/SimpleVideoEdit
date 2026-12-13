from model.ae_effect import EffectArgs
from service.ae.effect import delete_effect

NAME = "ae_delete_effect"
DESCRIPTION = "按 effect_index 删除图层上的 AE 效果实例。"
INPUT_MODEL = EffectArgs
execute = delete_effect
