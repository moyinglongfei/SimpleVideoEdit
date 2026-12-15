from model.ae_project import AfterEffectsAppArgs
from service.ae.project import ae_list_projects

NAME = "list_projects"
DESCRIPTION = "列出已登记的 AE 工程、路径、时间和素材数量。可以在 AE 关闭时查询。"
INPUT_MODEL = AfterEffectsAppArgs


def execute(_: AfterEffectsAppArgs) -> dict:
    return {"projects": ae_list_projects()}
