from model.composition import PlacePrecompositionArgs
from service.ae.composition import place_precomposition

NAME = "place_precomposition"
DESCRIPTION = "把 source_comp_id 对应的已有 AE 合成作为一个图层放入 comp_id。可指定 placement_seconds 和 duration_seconds，或填 script_item_id 使用脚本时间，并用 layout={layout_id} 指定图层位置。布局来自其他条目时可在 layout 中单独指定 script_item_id。"
INPUT_MODEL = PlacePrecompositionArgs
execute = place_precomposition
