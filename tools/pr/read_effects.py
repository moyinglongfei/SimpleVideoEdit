from model.effect import ReadEffectsArgs
from service.pr.effect import read_effects

NAME = "premiere_read_effects"
DESCRIPTION = "读取当前 Premiere 安装中的普通视频效果和视频过渡，并将两类效果更新到本地目录。"
INPUT_MODEL = ReadEffectsArgs
execute = read_effects
