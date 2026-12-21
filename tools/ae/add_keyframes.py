from model.ae_effect import SetKeyframesArgs
from service.ae.effect import ae_add_keyframes

NAME = "ae_add_keyframes"
DESCRIPTION = (
    "为 property_path 指定的 AE 原生属性添加或更新关键帧，支持 ease、归一化 Bézier curve、in_ease/out_ease 和时间重映射。"
    "动画制作规则：严禁暴力 K 帧，禁止逐帧或通过密集关键帧采样模拟插值和缓动。"
    "只在动画起止、方向或目标值变化等关键节点设置关键帧，必须使用 AE 原生速度曲线控制节点之间的动画，"
    "通过 ease、curve 或 in_ease/out_ease 实现加减速、缓入缓出等过渡效果。"
)
INPUT_MODEL = SetKeyframesArgs
execute = ae_add_keyframes
