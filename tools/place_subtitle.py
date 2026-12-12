from model.element import PlaceSubtitleArgs
from service.element import place_subtitle

NAME = "premiere_place_subtitle"
DESCRIPTION = "先用 premiere_close_project 保存并关闭目标工程。Premiere Pro 应用可保持运行。创建一条原生字幕轨，支持字体和字号，同时登记素材和片段。"
INPUT_MODEL = PlaceSubtitleArgs
execute = place_subtitle
