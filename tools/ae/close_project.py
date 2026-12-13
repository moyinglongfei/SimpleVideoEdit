from model.ae_project import ReadProjectArgs
from service.ae.project import close_project

NAME = "ae_close_project"
DESCRIPTION = "通过 AE Link 保存并关闭当前 AE 工程。可提供 .aep 绝对路径或 AE 工程 ID 来核对目标。"
INPUT_MODEL = ReadProjectArgs
execute = close_project
