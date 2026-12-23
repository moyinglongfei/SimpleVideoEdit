from model.clip import EditClipPropertiesArgs
from service.pr.clip import edit_clip_properties

NAME = "edit_clip_properties"
DESCRIPTION = "编辑视频片段的位置、缩放、旋转或不透明度；传 layout 可居中适配矩形区域并替代 position 与 scale_percent。"
INPUT_MODEL = EditClipPropertiesArgs
execute = edit_clip_properties
