from model.pr_element import PlaceVideoArgs
from service.pr import place_video

NAME = "place_video"
DESCRIPTION = (
    "在当前序列放置原始视频及源音频，可分别设置序列放置时间、素材截取入点和时长。"
    "传 layout={script_item_id, layout_id} 可将视频画面居中并等比缩放至矩形区域内。"
    "使用 layout 时省略 position 和 scale_percent。剪辑、合成和动画在 Premiere 内完成。"
)
INPUT_MODEL = PlaceVideoArgs
execute = place_video
