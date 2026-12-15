from model.ae_effect import AeReadEffectParametersArgs
from service.ae.effect import ae_read_effect_parameters

NAME = "ae_read_effect_parameters"
DESCRIPTION = "读取图层的效果实例、参数值、完整属性路径和关键帧。effect_index 为 1-based，省略时读取全部。"
INPUT_MODEL = AeReadEffectParametersArgs
execute = ae_read_effect_parameters
