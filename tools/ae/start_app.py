from model.ae_project import StartAfterEffectsArgs
from service.ae.project import ae_start_app

NAME = "ae_start_app"
DESCRIPTION = "启动 After Effects 并检查 AE Link 状态（可指定 AfterFX.exe 路径）。"
INPUT_MODEL = StartAfterEffectsArgs
execute = ae_start_app
