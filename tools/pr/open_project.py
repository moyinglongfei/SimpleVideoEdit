from model.pr_project import OpenProjectArgs
from service.pr.project import pr_open_project

NAME = "pr_open_project"
DESCRIPTION = "打开或激活 PR 工程并关联当前工作间（可传工程 ID 或 .prproj 路径，省略用工作间工程；PR 未运行时先启动）。"
INPUT_MODEL = OpenProjectArgs
execute = pr_open_project
