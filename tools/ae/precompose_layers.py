from model.ae_composition import PrecomposeLayersArgs
from service.ae.composition import precompose_layers

NAME = "ae_precompose_layers"
DESCRIPTION = "把指定合成内的多个图层移入一个新预合成，原合成用一个引用图层替换它们。"
INPUT_MODEL = PrecomposeLayersArgs
execute = precompose_layers
