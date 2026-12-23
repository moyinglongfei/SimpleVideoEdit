from model.ae_element import PlaceElementArgs
from service.ae.element import place_element

NAME = "place_element"
DESCRIPTION = (
    "在 AE 合成中新建图层（图/视/音、文字、矩形/椭圆/三角形、纯色、调整层、空对象、摄像机、灯光）。"
    "支持 script_item_id 定时与 layout 区域中心定位；文字字体仅限 read_preference 的 available_fonts；"
    "分层 PSD 用 element.kind=image 且 import_mode=layered，返回 precomposition_id。"
)
INPUT_MODEL = PlaceElementArgs
execute = place_element
