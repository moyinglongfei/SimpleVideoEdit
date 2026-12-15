from model.pr_project import SaveProjectArgs
from service.pr.project import pr_save_project

NAME = "pr_save_project"
DESCRIPTION = "校验工程 ID 和版本后，立即保存当前 Premiere Pro 工程。"
INPUT_MODEL = SaveProjectArgs
execute = pr_save_project
