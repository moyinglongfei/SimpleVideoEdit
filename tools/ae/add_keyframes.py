from model.ae_effect import SetKeyframesArgs
from service.ae.effect import ae_add_keyframes

NAME = "ae_add_keyframes"
DESCRIPTION = "为 property_path 指定的 AE 原生属性添加或更新关键帧，支持 ease、归一化 Bézier curve、in_ease/out_ease 和时间重映射。"
INPUT_MODEL = SetKeyframesArgs
execute = ae_add_keyframes
