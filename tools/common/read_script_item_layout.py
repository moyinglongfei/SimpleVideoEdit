from model.layout import ReadScriptItemLayoutArgs
from service.script import read_script_item_layout

NAME = "read_script_item_layout"
DESCRIPTION = (
    "按 script_item_id 读取当前工作间的 PR 或 AE 脚本条目布局。"
    "返回画布的序列或合成 ID、宽高、各区域的 layout_id、名称、像素顶点与中心点 center_x、center_y，以及编辑所需的 revision。"
    "尚无布局时 scene_layout 为 null，仍会返回 revision。"
)
INPUT_MODEL = ReadScriptItemLayoutArgs
execute = read_script_item_layout
