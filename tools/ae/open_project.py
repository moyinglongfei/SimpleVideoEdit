from model.ae_project import ProjectFileArgs
from service.ae.project import ae_open_project

NAME = "ae_open_project"
DESCRIPTION = "通过 AE Link 打开 .aep 并关联到当前工作间。可传绝对路径或工程 ID，省略时打开已关联的 AE 工程。"
INPUT_MODEL = ProjectFileArgs
execute = ae_open_project
