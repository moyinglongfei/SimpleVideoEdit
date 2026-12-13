from model.pr_project import SwitchProjectArgs
from service.pr.project import switch_project

NAME = "premiere_switch_project"
DESCRIPTION = "打开或激活目标 Premiere 工程，并将当前工作间切换到它。可使用工程 ID 或 .prproj 绝对路径。"
INPUT_MODEL = SwitchProjectArgs
execute = switch_project
