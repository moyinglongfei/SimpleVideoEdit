from model.clip import EditClipPropertiesArgs
from service.pr.clip import edit_clip_properties

NAME = "edit_clip_properties"
DESCRIPTION = (
    "编辑视频片段的位置、等比缩放、旋转或不透明度。"
    "传 layout={script_item_id, layout_id} 可将有可用素材宽高的片段居中并等比放入矩形区域，替代 position 和 scale_percent。"
)
INPUT_MODEL = EditClipPropertiesArgs
execute = edit_clip_properties
