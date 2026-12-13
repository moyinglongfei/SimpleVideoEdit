from model.ae_layer import MoveLayerArgs
from service.ae.layer import move_layer

NAME = "ae_move_layer"
DESCRIPTION = "先把图层复制到目标合成，确认副本后删除源图层。可指定目标图层顺序。"
INPUT_MODEL = MoveLayerArgs
execute = move_layer
