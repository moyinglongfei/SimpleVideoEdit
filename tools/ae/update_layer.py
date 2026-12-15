from model.layer import UpdateLayerArgs
from service.ae.layer import update_layer

NAME = "update_layer"
DESCRIPTION = (
    "调整指定 AE 图层的名称、时间、顺序、开关、静态变换、文字和 blending_mode。"
    "用 three_d_layer 切换二维或三维。一起编辑变换时，坐标按切换后的维度填写。"
    "用 parent_layer_id 设置同合成的父图层。用 track_matte_layer_id 和 track_matte_type 设置轨道遮罩。"
    "显式传对应的图层 ID 为 null 可解除关系。"
)
INPUT_MODEL = UpdateLayerArgs
execute = update_layer
