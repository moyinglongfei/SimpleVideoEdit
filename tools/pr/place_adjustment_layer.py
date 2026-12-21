from model.pr_element import PlaceAdjustmentLayerArgs
from service.pr import place_adjustment_layer

NAME = "place_adjustment_layer"
DESCRIPTION = (
    "通过 Pymiere 将原生调整图层放到当前活动序列的指定视频轨和时间，登记素材与片段。"
    "传 script_item_id 使用脚本条目的放置时间和持续时长。"
    "优先复用工程里的调整图层素材。当 Premiere 提供创建接口时可自动创建。"
)
INPUT_MODEL = PlaceAdjustmentLayerArgs
execute = place_adjustment_layer
