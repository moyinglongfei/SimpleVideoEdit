"""After Effects 服务包。"""

from .composition import place_precomposition, precompose_layers
from .effect import (
    add_effect, ae_add_keyframes, apply_animation_preset, apply_puppet_pins, delete_effect, list_eases, read_animation_presets,
    ae_read_effect_parameters, ae_read_effects, read_keyframe_properties, update_effect,
)
from .element import place_element, place_mask
from .layer import copy_layer, delete_layer, edit_path, move_layer, read_layer, update_layer

__all__ = ["adapters", "project", "composition", "layer", "element", "effect",
           "place_element", "place_mask", "place_precomposition", "precompose_layers",
           "read_layer", "update_layer", "copy_layer", "move_layer", "delete_layer", "edit_path",
           "ae_read_effects", "ae_read_effect_parameters", "add_effect", "update_effect", "delete_effect", "read_animation_presets",
           "apply_animation_preset", "apply_puppet_pins", "list_eases", "read_keyframe_properties", "ae_add_keyframes"]
