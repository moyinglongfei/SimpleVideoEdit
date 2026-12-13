from model.ae_effect import ReadPresetsArgs
from service.ae.effect import read_animation_presets

NAME = "ae_read_animation_presets"
DESCRIPTION = "列出 AE 安装目录、用户预设目录或指定目录内的 .ffx 动画预设。"
INPUT_MODEL = ReadPresetsArgs
execute = read_animation_presets
