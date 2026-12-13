from model.script import EditScriptItemArgs
from service.script import edit_script_item

NAME = "premiere_edit_script_item"
DESCRIPTION = (
    "通过 script_item_id 部分修改当前工程脚本条目的内容、引用素材或持续秒数。"
    "时长改变时，从本条开始跨章节重新累加后续条目的始末时间。返回更新后的脚本。"
    "素材列表传空数组可清空，省略的字段沿用原值。"
)
INPUT_MODEL = EditScriptItemArgs
execute = edit_script_item
