from model.pr_element import PlaceSubtitleArgs
from service.pr import place_subtitle

NAME = "place_subtitle"
DESCRIPTION = "先用 pr_close_project 保存并关闭目标工程。Premiere Pro 应用可保持运行。创建一条原生字幕轨，支持字体和字号，同时登记素材和片段。传 script_item_id 使用脚本条目的放置时间和持续时长。字体仅可使用 read_preference 返回的 available_fonts。"
INPUT_MODEL = PlaceSubtitleArgs
execute = place_subtitle
