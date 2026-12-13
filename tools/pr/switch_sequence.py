from model.sequence import SwitchSequenceArgs
from service.pr.sequence import switch_sequence

NAME = "premiere_switch_sequence"
DESCRIPTION = "打开当前工作间工程中的指定序列，将它设为后续时间轴编辑的活动序列。"
INPUT_MODEL = SwitchSequenceArgs
execute = switch_sequence
