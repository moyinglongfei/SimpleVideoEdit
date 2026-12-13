from model.ae_layer import LayerArgs
from service.ae.layer import delete_layer

NAME = "ae_delete_layer"
DESCRIPTION = "删除指定 AE 图层并同步工程。"
INPUT_MODEL = LayerArgs
execute = delete_layer
