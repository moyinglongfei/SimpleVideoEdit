from model.ae_element import PlaceElementArgs
from service.ae.element import place_element

NAME = "place_element"
DESCRIPTION = (
    "在指定 AE 合成中新建图层，支持图片、视频、音频、原生文字、矩形、椭圆、三角形、纯色、调整层、空对象、摄像机和灯光。"
    "原生文字字体仅可使用 read_preference 返回的 available_fonts。"
    "文字支持 tracking 字距、leading 行距、baseline_shift、justification 及 stroke_color/stroke_width 描边。"
    "原生形状支持 stroke_color/stroke_width 描边和 repeater 重复器，可设置副本数、偏移、变换和透明度；fill_color=null 可关闭填充。"
    "用 placement_seconds 指定在合成上的放置时间，用 duration_seconds 指定时长。"
    "可传 script_item_id 自动采用脚本条目的起点和持续时长，同时用 layout={layout_id} 指定区域中心作为图层位置。布局来自其他条目时可在 layout 中单独指定 script_item_id。"
    "用 element.kind=image、import_mode=layered 导入 PSD，并把保留图层尺寸的预合成放进目标合成。"
    "返回 precomposition_id，可进入该合成编辑各个 PSD 图层。"
    "摄像机使用 element.kind=camera，可设置观察目标 [x, y] 和 transform.position [x, y, z]。"
    "灯光使用 element.kind=light，支持 spot、point、parallel、ambient，可设颜色和强度。"
)
INPUT_MODEL = PlaceElementArgs
execute = place_element
