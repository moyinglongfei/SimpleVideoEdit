from model.pr_project import CreateProjectArgs
from service.pr.project import create_project

NAME = "premiere_create_project"
DESCRIPTION = "在 projects 下新建独立目录和空白 Premiere Pro 工程，返回工程路径和 ID。"
INPUT_MODEL = CreateProjectArgs
execute = create_project
