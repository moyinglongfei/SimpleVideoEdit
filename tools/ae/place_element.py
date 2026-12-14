from model.ae_element import PlaceElementArgs
from service.ae.element import place_element

NAME = "ae_place_element"
DESCRIPTION = "在指定 AE 合成中新建图层，支持图片、视频、音频、原生文字、矩形、椭圆、三角形、纯色、调整层和空对象。"
INPUT_MODEL = PlaceElementArgs
execute = place_element
