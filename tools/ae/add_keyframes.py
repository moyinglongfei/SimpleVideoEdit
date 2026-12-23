from model.ae_effect import SetKeyframesArgs
from service.ae.effect import ae_add_keyframes

NAME = "ae_add_keyframes"
DESCRIPTION = (
    "为 property_path 指定的 AE 属性添加或更新关键帧（支持 ease、curve、in_ease/out_ease、时间重映射）。"
    "严禁逐帧暴力 K 帧，仅在关键节点设帧并用 AE 原生速度曲线控缓动。"
)
INPUT_MODEL = SetKeyframesArgs
execute = ae_add_keyframes
