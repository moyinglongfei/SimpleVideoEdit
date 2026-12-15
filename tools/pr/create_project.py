from model.pr_project import PrCreateProjectArgs
from service.pr.project import pr_create_project

NAME = "pr_create_project"
DESCRIPTION = "在 projects 下新建独立目录和空白 Premiere Pro 工程，返回工程路径和 ID。"
INPUT_MODEL = PrCreateProjectArgs
execute = pr_create_project
