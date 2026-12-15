from model.pr_effect import PrReadEffectsArgs
from service.pr.effect import pr_read_effects

NAME = "pr_read_effects"
DESCRIPTION = "读取当前 Premiere 安装中的普通视频效果和视频过渡，并将两类效果更新到本地目录。"
INPUT_MODEL = PrReadEffectsArgs
execute = pr_read_effects
