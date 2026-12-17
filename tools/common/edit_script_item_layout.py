from model.layout import EditScriptItemLayoutArgs
from service.script import edit_script_item_layout

NAME = "edit_script_item_layout"
DESCRIPTION = (
    "按 script_item_id 创建或编辑布局。先读取 revision，再提交完整的布局区域列表。"
    "首次创建时传 sequence_id 或 comp_id；已有布局时可省略并保留原画布。"
    "区域顶点从画布左上角按像素计。修改已有区域时保留 layout_id，新区域省略它。"
    "用于 PR 素材自动适配的矩形需要四个沿边界排列的顶点，且边与画布平行。"
    "保存会触发脚本更新通知。布局被多个条目共享时，编辑会同步到这些条目。"
)
INPUT_MODEL = EditScriptItemLayoutArgs
execute = edit_script_item_layout
