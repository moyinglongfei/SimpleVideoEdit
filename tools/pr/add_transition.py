from model.effect import AddTransitionArgs
from service.pr.effect import add_transition

NAME = "premiere_add_transition"
DESCRIPTION = "给同轨相邻片段添加转场。用 duration_frames 定义总长，用 cut_frame 指定剪切点距转场开始的帧数。"
INPUT_MODEL = AddTransitionArgs
execute = add_transition
