from model.pr_project import PremiereAppArgs
from service.pr.project import start_app

NAME = "premiere_start_app"
DESCRIPTION = "启动本机 Adobe Premiere Pro 应用，返回进程 ID 和 Pymiere Link 的就绪状态。"
INPUT_MODEL = PremiereAppArgs
execute = start_app
