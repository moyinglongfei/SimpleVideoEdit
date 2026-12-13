from model.ae_project import ProjectFileArgs
from service.ae.project import open_project

NAME = "ae_open_project"
DESCRIPTION = "通过 AE Link 按绝对路径或已登记的 AE 工程 ID 打开 .aep，并同步工程和素材。"
INPUT_MODEL = ProjectFileArgs
execute = open_project
