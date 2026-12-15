from model.layer import PlaceMaskArgs
from service.ae.element import place_mask

NAME = "place_mask"
DESCRIPTION = (
    "在指定合成的已有图层上创建原生蒙版。用图层自己的像素坐标指定 path.vertices，"
    "入、出切线是相对顶点的向量。返回蒙版编号和 property_path，可直接交给 edit_path 设置路径关键帧。"
)
INPUT_MODEL = PlaceMaskArgs
execute = place_mask
