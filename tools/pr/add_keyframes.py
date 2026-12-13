from model.effect import AddKeyframesArgs
from service.pr.effect import add_keyframes

NAME = "premiere_add_keyframes"
DESCRIPTION = (
    "为片段及其原生文字、形状等图形图层添加关键帧。先用 premiere_read_project 获取实际 clip_id，"
    "再用 premiere_read_effect_parameters 找到该图层的组件编号和支持关键帧的参数编号，"
    "按返回的值类型提交位置、缩放、旋转、不透明度等属性。一次处理一个参数，可传多个序列时间。"
)
INPUT_MODEL = AddKeyframesArgs
execute = add_keyframes
