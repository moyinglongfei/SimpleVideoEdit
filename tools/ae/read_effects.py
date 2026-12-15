from model.ae_effect import AeReadEffectsArgs
from service.ae.effect import ae_read_effects

NAME = "ae_read_effects"
DESCRIPTION = "同步 AE 已安装的效果目录到 SQLite，或用 cached 读取缓存，可按匹配名、显示名、类别搜索。"
INPUT_MODEL = AeReadEffectsArgs
execute = ae_read_effects
