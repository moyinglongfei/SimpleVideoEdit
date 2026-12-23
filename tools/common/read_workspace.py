from model.workspace import ReadWorkspaceArgs
from service.workspace import read_workspace

NAME = "read_workspace"
DESCRIPTION = "读取当前工作间配置、字体偏好及 PR/AE 进程、Link 连接与活动序列/合成。"
INPUT_MODEL = ReadWorkspaceArgs


def execute(_: ReadWorkspaceArgs) -> dict:
    return read_workspace()
