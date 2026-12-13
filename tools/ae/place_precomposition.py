from model.ae_composition import PlacePrecompositionArgs
from service.ae.composition import place_precomposition

NAME = "ae_place_precomposition"
DESCRIPTION = "把 source_comp_id 对应的已有 AE 合成作为一个图层放入 comp_id。"
INPUT_MODEL = PlacePrecompositionArgs
execute = place_precomposition
