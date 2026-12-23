from model.layout import ReadScriptItemLayoutArgs
from service.script import read_script_item_layout

NAME = "read_script_item_layout"
DESCRIPTION = "按 script_item_id 读取 PR/AE 脚本条目布局、画布尺寸、区域顶点/中心及编辑所需 revision。"
INPUT_MODEL = ReadScriptItemLayoutArgs
execute = read_script_item_layout
