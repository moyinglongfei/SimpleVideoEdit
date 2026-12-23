from model.pr_element import PlaceTextArgs
from service.pr import place_text

NAME = "place_text"
DESCRIPTION = (
    "需先用 pr_close_project 关闭目标工程（PR 应用可保持运行）再离线放置原生文字。"
    "支持 script_item_id 定时、font_size/fit_box 控字号或 layout 矩形自动估算字号并居中（用 layout 时省略 position、font_size 和 fit_box；默认 72）；"
    "字体仅限 read_preference 的 available_fonts。"
)
INPUT_MODEL = PlaceTextArgs
execute = place_text
