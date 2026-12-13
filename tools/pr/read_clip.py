from model.clip import ReadClipArgs
from service.pr.clip import read_clip

NAME = "premiere_read_clip"
DESCRIPTION = "查询当前序列中指定片段的轨道、源素材、时间和属性。"
INPUT_MODEL = ReadClipArgs
execute = read_clip
