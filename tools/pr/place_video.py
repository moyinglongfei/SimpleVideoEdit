from model.pr_element import PlaceVideoArgs
from service.pr import place_video

NAME = "place_video"
DESCRIPTION = "在当前序列放置原始视频及源音频。支持 script_item_id 定时（仍可单独设素材入点）与 layout 矩形居中适配（用 layout 时省略 position 和 scale_percent）。"
INPUT_MODEL = PlaceVideoArgs
execute = place_video
