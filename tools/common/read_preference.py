from model.preference import ReadPreferenceArgs
from service.preference import read_preference

NAME = "read_preference"
DESCRIPTION = "读取当前 preference_id、提示词预设 ID prompt_preset_id、字体白名单 allowed_fonts 及本机可使用的 available_fonts（PostScript 名称）。放置文字或字幕前查询。"
INPUT_MODEL = ReadPreferenceArgs


def execute(_: ReadPreferenceArgs) -> dict:
    return read_preference()
