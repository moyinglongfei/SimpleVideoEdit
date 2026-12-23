from model.pr_project import ExportSequenceArgs
from service.pr.project import export_sequence

NAME = "export_sequence"
DESCRIPTION = "用 Premiere 传入 .epr 预设原生导出指定或活动序列到新的输出路径。"
INPUT_MODEL = ExportSequenceArgs
execute = export_sequence
