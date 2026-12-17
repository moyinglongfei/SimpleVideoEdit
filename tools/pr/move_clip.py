from model.clip import MoveClipArgs
from service.pr.clip import move_clip

NAME = "move_clip"
DESCRIPTION = "用 placement_seconds 指定片段在原轨道上的新起点，保留其时长。"
INPUT_MODEL = MoveClipArgs
execute = move_clip
