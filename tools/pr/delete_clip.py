from model.clip import ClipEditArgs
from service.pr.clip import delete_clip

NAME = "premiere_delete_clip"
DESCRIPTION = "删除指定片段，保留其它片段的时间位置。"
INPUT_MODEL = ClipEditArgs
execute = delete_clip
