from model.script import EditScriptItemArgs
from service.script import edit_script_item

NAME = "edit_script_item"
DESCRIPTION = "按 script_item_id 修改指定 PR/AE 工程的脚本条目内容、时间轴、布局或时长（改时长会跨章节重算后续时间）。"
INPUT_MODEL = EditScriptItemArgs
execute = edit_script_item
