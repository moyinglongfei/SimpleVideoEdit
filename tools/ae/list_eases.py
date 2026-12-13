from model.ae_project import AfterEffectsAppArgs
from service.ae.effect import list_eases

NAME = "ae_list_eases"
DESCRIPTION = "查询 AE 关键帧可选的 GSAP 风格缓动名和对应 Bézier 控制点。"
INPUT_MODEL = AfterEffectsAppArgs


def execute(_: AfterEffectsAppArgs) -> dict:
    return list_eases()
