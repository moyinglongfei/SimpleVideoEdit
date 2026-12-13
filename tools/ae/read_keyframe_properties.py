from model.ae_effect import ReadKeyframePropertiesArgs
from service.ae.effect import read_keyframe_properties

NAME = "ae_read_keyframe_properties"
DESCRIPTION = "查询指定图层可设置关键帧的属性及现有关键帧。property_path 可定位效果、蒙版、文字或任意属性组。"
INPUT_MODEL = ReadKeyframePropertiesArgs
execute = read_keyframe_properties
