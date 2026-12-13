from model.ae_layer import CopyLayerArgs
from service.ae.layer import copy_layer

NAME = "ae_copy_layer"
DESCRIPTION = "复制指定 AE 图层。可用 target_comp_id 指定目标合成，target_index 指定图层顺序。"
INPUT_MODEL = CopyLayerArgs
execute = copy_layer
