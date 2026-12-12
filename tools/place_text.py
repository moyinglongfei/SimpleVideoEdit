from model.element import PlaceTextArgs
from service.element import place_text

NAME = "premiere_place_text"
DESCRIPTION = (
    "先用 premiere_close_project 保存并关闭目标工程，再放置可编辑的原生文字。Premiere Pro 应用可保持运行。"
    "可直接传 font_size，也可传 fit_box 的 width_percent 和/或 height_percent，让后端按文字内容、"
    "已安装字体和序列尺寸估算字号。两项均省略时字号为 72。支持字体、位置、缩放、旋转及不透明度。"
)
INPUT_MODEL = PlaceTextArgs
execute = place_text
