from model.ae_composition import SwitchCompositionArgs
from service.ae.composition import switch_composition

NAME = "ae_switch_composition"
DESCRIPTION = "按 comp_id 打开 AE 当前工程中的合成。用 ae_read_project 查询合成 ID。"
INPUT_MODEL = SwitchCompositionArgs
execute = switch_composition
