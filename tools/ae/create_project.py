from model.ae_project import AeCreateProjectArgs
from service.ae.project import ae_create_project

NAME = "ae_create_project"
DESCRIPTION = "新建、保存并登记 .aep 工程（传 project_name 或 projects 内 project_path，可选 switch_workspace）。"
INPUT_MODEL = AeCreateProjectArgs
execute = ae_create_project
