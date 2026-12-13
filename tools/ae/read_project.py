from model.ae_project import ReadProjectArgs
from service.ae.project import read_project

NAME = "ae_read_project"
DESCRIPTION = "实时读取当前 AE 工程的合成、图层、素材及项目面板文件夹。提供 project_id 可离线查上次同步的工程快照。"
INPUT_MODEL = ReadProjectArgs
execute = read_project
