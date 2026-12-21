from model.workspace import ReadWorkspaceArgs
from service.workspace import read_workspace

NAME = "read_workspace"
DESCRIPTION = "读取当前工作间的全部字段、当前字体偏好，以及 PR、AE 的进程、Link 连接和实际活动序列或合成。没有当前工作间时 workspace 为 null。"
INPUT_MODEL = ReadWorkspaceArgs


def execute(_: ReadWorkspaceArgs) -> dict:
    return read_workspace()
