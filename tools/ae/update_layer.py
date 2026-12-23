from model.layer import UpdateLayerArgs
from service.ae.layer import update_layer

NAME = "update_layer"
DESCRIPTION = (
    "修改 AE 图层名称、时间、顺序、开关、变换、文字、blending_mode、three_d_layer（同改变换按切换后维度填）、"
    "父图层及轨道遮罩（传对应图层 ID 为 null 可解除关系）。"
)
INPUT_MODEL = UpdateLayerArgs
execute = update_layer
