from model.ae_project import AeReadProjectArgs
from service.ae.project import ae_save_project

NAME = "ae_save_project"
DESCRIPTION = "校验工程和版本后，立即保存当前工作间关联的 After Effects 工程。也可用于重试失败的自动保存。"
INPUT_MODEL = AeReadProjectArgs
execute = ae_save_project
