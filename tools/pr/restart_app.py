from model.pr_project import RestartPremiereArgs
from service.pr.project import restart_app

NAME = "restart_app"
DESCRIPTION = "自动保存全部工程并重启 Premiere，默认重新打开退出前活动工程。"
INPUT_MODEL = RestartPremiereArgs
execute = restart_app
