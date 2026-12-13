from model.clip import SetClipSpeedArgs
from service.pr.clip import set_clip_speed

NAME = "premiere_set_clip_speed"
DESCRIPTION = "调整单个片段的播放速度，并按速度调整时间轴时长。"
INPUT_MODEL = SetClipSpeedArgs
execute = set_clip_speed
