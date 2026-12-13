from model.ae_effect import AddEffectArgs
from service.ae.effect import add_effect

NAME = "ae_add_effect"
DESCRIPTION = "用已安装效果的 match_name 给目标 AE 图层添加一个原生效果实例。"
INPUT_MODEL = AddEffectArgs
execute = add_effect
