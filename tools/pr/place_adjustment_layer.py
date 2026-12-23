from model.pr_element import PlaceAdjustmentLayerArgs
from service.pr import place_adjustment_layer

NAME = "place_adjustment_layer"
DESCRIPTION = "在当前活动序列放置原生调整图层（优先复用已有素材），支持 script_item_id 定时。"
INPUT_MODEL = PlaceAdjustmentLayerArgs
execute = place_adjustment_layer
