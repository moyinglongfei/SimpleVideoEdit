from model.pr_project import OpenProjectArgs
from service.pr.project import open_project

NAME = "premiere_open_project"
DESCRIPTION = "打开或激活 Premiere 工程并关联当前工作间。可传工程 ID 或 .prproj 绝对路径，均省略时使用工作间工程。Premiere 未运行时会先启动。"
INPUT_MODEL = OpenProjectArgs
execute = open_project
