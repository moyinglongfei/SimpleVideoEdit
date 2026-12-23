from model.ae_project import ProjectFileArgs
from service.ae.project import ae_open_project

NAME = "ae_open_project"
DESCRIPTION = "通过 AE Link 打开 .aep 并关联当前工作间（可传路径或工程 ID，省略打开已关联工程）。"
INPUT_MODEL = ProjectFileArgs
execute = ae_open_project
