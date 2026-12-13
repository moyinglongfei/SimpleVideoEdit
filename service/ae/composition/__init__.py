"""After Effects 合成的公开入口。"""

from .crud import capture_frame, create_composition, place_precomposition, precompose_layers, switch_composition

__all__ = ["capture_frame", "create_composition", "switch_composition", "place_precomposition", "precompose_layers"]
