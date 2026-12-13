from model.sequence import CreateSequenceArgs
from service.pr.sequence import create_sequence

NAME = "premiere_create_sequence"
DESCRIPTION = "在当前 Premiere Pro 工程新建并打开序列，按参数设置分辨率、帧率、轨道数和音频采样率，再保存工程。"
INPUT_MODEL = CreateSequenceArgs
execute = create_sequence
