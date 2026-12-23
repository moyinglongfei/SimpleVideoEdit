from model.layout import EditScriptItemLayoutArgs
from service.script import edit_script_item_layout

NAME = "edit_script_item_layout"
DESCRIPTION = "按 script_item_id 创建或更新布局（先读 revision 并提交完整区域列表；首次传 sequence_id 或 comp_id，顶点以画布左上角计，改已有区域保留 layout_id，PR 适配矩形须四顶点且边与画布平行）。"
INPUT_MODEL = EditScriptItemLayoutArgs
execute = edit_script_item_layout
