from model.ae_element import PlaceElementArgs
from service.ae.element import place_element

NAME = "place_element"
DESCRIPTION = (
    "在指定 AE 合成中新建图层，支持图片、视频、音频、原生文字、矩形、椭圆、三角形、纯色、调整层、空对象、摄像机和灯光。"
    "用 placement_seconds 指定在合成上的放置时间，用 duration_seconds 指定时长。"
    "用 element.kind=image、import_mode=layered 导入 PSD，并把保留图层尺寸的预合成放进目标合成。"
    "返回 precomposition_id，可进入该合成编辑各个 PSD 图层。"
    "摄像机使用 element.kind=camera，可设置观察目标 [x, y] 和 transform.position [x, y, z]。"
    "灯光使用 element.kind=light，支持 spot、point、parallel、ambient，可设颜色和强度。"
)
INPUT_MODEL = PlaceElementArgs
execute = place_element
