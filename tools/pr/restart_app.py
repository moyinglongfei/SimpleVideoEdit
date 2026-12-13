from model.pr_project import RestartPremiereArgs
from service.pr.project import restart_app

NAME = "premiere_restart_app"
DESCRIPTION = "自动保存全部打开的工程，正常退出并重启 Premiere。尚无路径的工程会另存到 projects，默认重新打开退出前活动的工程。"
INPUT_MODEL = RestartPremiereArgs
execute = restart_app
