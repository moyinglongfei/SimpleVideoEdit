from model.preference import ReadPreferenceArgs
from service.preference import read_preference

NAME = "read_preference"
DESCRIPTION = "读取当前偏好、提示词预设 ID、字体白名单及本机可用字体 available_fonts（PostScript 名，放文字/字幕前查询）。"
INPUT_MODEL = ReadPreferenceArgs


def execute(_: ReadPreferenceArgs) -> dict:
    return read_preference()
