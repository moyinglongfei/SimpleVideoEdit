from model.pr_element import PlaceTextArgs
from service.pr import place_text

NAME = "place_text"
DESCRIPTION = (
    "先用 pr_close_project 保存并关闭目标工程，再放置可编辑的原生文字。Premiere Pro 应用可保持运行。"
    "传 script_item_id 使用脚本条目的放置时间和持续时长。"
    "字体仅可使用 read_preference 返回的 available_fonts。"
    "可直接传 font_size，也可传 fit_box 的 width_percent 和/或 height_percent，让后端按文字内容、"
    "已安装字体和序列尺寸估算字号。可用 layout={layout_id}（沿用顶层 script_item_id）或 layout={script_item_id, layout_id} 按矩形区域估算字号并居中，"
    "使用 layout 时省略 position、font_size 和 fit_box。无字号或区域时字号为 72。"
)
INPUT_MODEL = PlaceTextArgs
execute = place_text
