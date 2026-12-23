from model.pr_element import PlaceImageArgs
from service.pr import place_image

NAME = "place_image"
DESCRIPTION = "在当前序列放置图片。支持 script_item_id 定时与 layout 矩形居中适配（用 layout 时省略 position 和 scale_percent）。"
INPUT_MODEL = PlaceImageArgs
execute = place_image
