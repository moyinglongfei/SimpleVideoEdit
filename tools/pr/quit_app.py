from model.pr_project import PremiereAppArgs
from service.pr.project import quit_app

NAME = "premiere_quit_app"
DESCRIPTION = "自动保存 Premiere 中全部打开的工程，再退出应用并确认进程停止。尚无路径的工程会另存到 projects，保存失败时停止退出。"
INPUT_MODEL = PremiereAppArgs
execute = quit_app
