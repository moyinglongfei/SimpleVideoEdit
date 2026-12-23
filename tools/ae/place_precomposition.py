from model.composition import PlacePrecompositionArgs
from service.ae.composition import place_precomposition

NAME = "place_precomposition"
DESCRIPTION = "将 source_comp_id 合成作为图层放入 comp_id，支持 script_item_id 定时与 layout 区域中心定位。"
INPUT_MODEL = PlacePrecompositionArgs
execute = place_precomposition
