from model.ae_project import ProjectFileArgs
from service.ae.project import delete_project

NAME = "ae_delete_project"
DESCRIPTION = "将 projects 目录内已关闭的 .aep 移到可恢复位置，并清除该工程的登记和素材关联。"
INPUT_MODEL = ProjectFileArgs
execute = delete_project
