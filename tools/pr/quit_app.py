from model.pr_project import PremiereAppArgs
from service.pr.project import pr_quit_app

NAME = "pr_quit_app"
DESCRIPTION = "自动保存 PR 中所有打开的工程（无路径则另存到 projects，保存失败则中止）并退出应用。"
INPUT_MODEL = PremiereAppArgs
execute = pr_quit_app
