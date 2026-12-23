from model.workspace import ImportProjectArgs
from service.workspace import import_project

NAME = "import_project"
DESCRIPTION = "导入已有的 .prproj 或 .aep 工程文件：自动识别类型，复制工程到 projects/<name>/，通过宿主打开并同步全部序列/合成、轨道/图层与素材到数据库和 element 表；可选 copy_media 将本地素材一并复制到 projects/<name>/media/ 并重链接。"
INPUT_MODEL = ImportProjectArgs
execute = import_project
