from model.pr_project import OrganizeAssetsArgs
from service.pr.project import organize_assets

NAME = "premiere_organize_assets"
DESCRIPTION = "按类型或指定路径整理 Premiere 项目面板中的素材，可将新素材导入指定素材箱。"
INPUT_MODEL = OrganizeAssetsArgs
execute = organize_assets
