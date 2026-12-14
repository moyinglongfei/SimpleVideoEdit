from model.ae_project import CreateProjectArgs
from service.ae.project import create_project

NAME = "ae_create_project"
DESCRIPTION = "创建、保存并登记新的 .aep 工程。提供 project_name 或 projects 目录内的 project_path，可选 switch_workspace。"
INPUT_MODEL = CreateProjectArgs
execute = create_project
