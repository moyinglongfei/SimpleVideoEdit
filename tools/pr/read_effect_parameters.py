from model.pr_effect import PrReadEffectParametersArgs
from service.pr.effect import pr_read_effect_parameters

NAME = "pr_read_effect_parameters"
DESCRIPTION = "读取片段上已应用的效果组件、参数索引、值以及关键帧。可按效果名称或组件索引筛选。"
INPUT_MODEL = PrReadEffectParametersArgs
execute = pr_read_effect_parameters
