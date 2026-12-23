from model.pr_effect import AddTransitionArgs
from service.pr.effect import add_transition

NAME = "add_transition"
DESCRIPTION = "给同轨相邻片段添加转场（duration_frames 为总长，cut_frame 为切点距转场起点帧数）。"
INPUT_MODEL = AddTransitionArgs
execute = add_transition
