from model.ae_project import UpdateProjectArgs
from service.ae.project import update_project

NAME = "ae_update_project"
DESCRIPTION = "保存并同步当前 AE 工程，可修改色深或另存为 projects 目录内的新 .aep。"
INPUT_MODEL = UpdateProjectArgs
execute = update_project
