from model.script import EditScriptItemArgs
from service.script import edit_script_item

NAME = "edit_script_item"
DESCRIPTION = (
    "通过 script_item_id 修改脚本条目的内容、时间轴、布局或持续秒数。"
    "project_id 可传当前工作间绑定的 PR 工程 ID 或 AE 工程 ID，条目必须属于该工程。"
    "时长改变时，从本条开始跨章节重新累加后续条目的始末时间。返回更新后的脚本。"
    "返回的素材引用按目标序列的实际片段或目标合成的实际图层计算。"
)
INPUT_MODEL = EditScriptItemArgs
execute = edit_script_item
