from model.effect import ReadEffectParametersArgs
from service.pr.effect import read_effect_parameters

NAME = "premiere_read_effect_parameters"
DESCRIPTION = "读取片段上已应用的效果组件、参数索引、值以及关键帧。可按效果名称或组件索引筛选。"
INPUT_MODEL = ReadEffectParametersArgs
execute = read_effect_parameters
