from model.clip import CopyClipArgs
from service.pr.clip import copy_clip

NAME = "premiere_copy_clip"
DESCRIPTION = "复制单个 Premiere 片段到指定时间和同类型轨道。"
INPUT_MODEL = CopyClipArgs
execute = copy_clip
