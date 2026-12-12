from model.element import PlaceImageArgs
from service.element import place_image

NAME = "premiere_place_image"
DESCRIPTION = "在当前序列放置图片。可指定序列放置时间、显示时长、轨道和画面属性。"
INPUT_MODEL = PlaceImageArgs
execute = place_image
