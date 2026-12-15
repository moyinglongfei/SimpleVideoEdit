from model.ae_project import AeReadProjectArgs
from service.ae.project import ae_read_project

NAME = "ae_read_project"
DESCRIPTION = "实时读取工作间 AE 工程的合成、图层、素材和脚本。尚未关联时可读取 AE 当前打开的工程。传 project_id 可离线查询。"
INPUT_MODEL = AeReadProjectArgs
execute = ae_read_project
