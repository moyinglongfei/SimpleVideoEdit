from model.pr_element import PlaceSubtitleArgs
from service.pr import place_subtitle

NAME = "place_subtitle"
DESCRIPTION = "需先用 pr_close_project 关闭目标工程（PR 应用可保持运行）再创建原生字幕轨。支持 script_item_id 定时；字体仅限 read_preference 的 available_fonts。"
INPUT_MODEL = PlaceSubtitleArgs
execute = place_subtitle
