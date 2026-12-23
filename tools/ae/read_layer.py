from model.layer import ReadLayerArgs
from service.ae.layer import read_layer

NAME = "read_layer"
DESCRIPTION = "读取 AE 合成图层（省略 layer_id 列全部；cached=true 查上次同步记录）。"
INPUT_MODEL = ReadLayerArgs
execute = read_layer
