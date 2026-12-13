from model.clip import CutClipArgs
from service.pr.clip import cut_clip

NAME = "premiere_cut_clip"
DESCRIPTION = "在指定序列时间切开片段，可保留两段、左段或右段。"
INPUT_MODEL = CutClipArgs
execute = cut_clip
