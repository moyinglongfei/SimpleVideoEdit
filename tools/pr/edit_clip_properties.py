from model.clip import EditClipPropertiesArgs
from service.pr.clip import edit_clip_properties

NAME = "premiere_edit_clip_properties"
DESCRIPTION = "编辑视频片段的位置、等比缩放、旋转或不透明度。"
INPUT_MODEL = EditClipPropertiesArgs
execute = edit_clip_properties
