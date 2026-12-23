from model.pr_effect import AddKeyframesArgs
from service.pr.effect import pr_add_keyframes

NAME = "pr_add_keyframes"
DESCRIPTION = (
    "为 PR 片段或图形图层单个参数添加多帧关键帧。先用 pr_read_project 与 pr_read_effect_parameters 查 clip_id 和组件/参数编号；"
    "property=position 时每帧可用 layout 代替 value。"
)
INPUT_MODEL = AddKeyframesArgs
execute = pr_add_keyframes
