from model.pr_project import ProjectArgs
from service.pr.project import pr_close_project

NAME = "pr_close_project"
DESCRIPTION = "自动保存并关闭当前工作间的 Premiere 工程，保留工作间关联。可在关闭目标工程后离线放置原生文字和字幕。"
INPUT_MODEL = ProjectArgs
execute = pr_close_project
