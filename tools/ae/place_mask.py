from model.layer import PlaceMaskArgs
from service.ae.element import place_mask

NAME = "place_mask"
DESCRIPTION = "在 AE 图层上创建原生蒙版（path.vertices 用图层局部像素坐标，切线相对顶点），返回可交 edit_path 的 property_path。"
INPUT_MODEL = PlaceMaskArgs
execute = place_mask
