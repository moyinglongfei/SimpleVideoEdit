from model.pr_element import PlaceImageArgs
from service.pr import place_image

NAME = "place_image"
DESCRIPTION = (
    "在当前序列放置图片。可指定序列放置时间、显示时长、轨道和画面属性。"
    "传 script_item_id 使用脚本条目的放置时间和持续时长。"
    "传 layout={layout_id}（沿用顶层 script_item_id）或 layout={script_item_id, layout_id} 可在矩形区域内居中、等比缩放至刚好容纳整张图片。"
    "使用 layout 时省略 position 和 scale_percent。"
)
INPUT_MODEL = PlaceImageArgs
execute = place_image
