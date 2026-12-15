from model.ae_project import AfterEffectsAppArgs
from service.ae.project import ae_quit_app

NAME = "ae_quit_app"
DESCRIPTION = "通过 AE Link 保存当前工程并正常退出 After Effects，确认进程退出后返回。"
INPUT_MODEL = AfterEffectsAppArgs
execute = ae_quit_app
