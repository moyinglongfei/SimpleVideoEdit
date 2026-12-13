from model.ae_layer import UpdateLayerArgs
from service.ae.layer import update_layer

NAME = "ae_update_layer"
DESCRIPTION = "调整指定 AE 图层的名称、时间、顺序、开关、静态变换、文字和父图层。显式传 parent_layer_id: null 可解除父子关系。"
INPUT_MODEL = UpdateLayerArgs
execute = update_layer
