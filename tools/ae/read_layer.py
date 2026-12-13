from model.ae_layer import ReadLayerArgs
from service.ae.layer import read_layer

NAME = "ae_read_layer"
DESCRIPTION = "读取 AE 合成的图层，省略 layer_id 时列出全部。cached 为 true 时按工程 ID 查上次同步的记录。"
INPUT_MODEL = ReadLayerArgs
execute = read_layer
