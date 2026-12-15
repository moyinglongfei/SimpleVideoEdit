from model.pr_project import ExportSequenceArgs
from service.pr.project import export_sequence

NAME = "export_sequence"
DESCRIPTION = "用 Premiere 原生导出指定序列或活动序列。传入单文件 .epr 预设和新的输出路径，可导出整条序列、入出点或工作区域。"
INPUT_MODEL = ExportSequenceArgs
execute = export_sequence
