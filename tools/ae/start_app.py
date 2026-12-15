from model.ae_project import StartAfterEffectsArgs
from service.ae.project import ae_start_app

NAME = "ae_start_app"
DESCRIPTION = "启动 After Effects 并报告 AE Link 桥接是否就绪。自定义安装可指定 AfterFX.exe 的绝对路径。"
INPUT_MODEL = StartAfterEffectsArgs
execute = ae_start_app
