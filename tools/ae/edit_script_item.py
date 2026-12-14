from functools import partial

from model.script import AEEditScriptItemArgs
from service.script import edit_script_item

NAME = "ae_edit_script_item"
DESCRIPTION = (
    "按 script_item_id 更新当前工作间 AE 工程的脚本条目，可修改内容、素材或时长。"
    "时长改变时，跨章节重新计算本条和后续条目的起止时间。素材传空数组可清空。"
)
INPUT_MODEL = AEEditScriptItemArgs
execute = partial(edit_script_item, project_type="ae")
