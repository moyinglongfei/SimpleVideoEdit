from model.clip import MoveClipArgs
from service.pr.clip import move_clip

NAME = "premiere_move_clip"
DESCRIPTION = "移动单个片段在原轨道上的时间轴起点，保留其时长。"
INPUT_MODEL = MoveClipArgs
execute = move_clip
