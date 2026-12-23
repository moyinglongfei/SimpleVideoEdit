"""After Effects 合成的公开入口。"""

from ..project.output import ae_export_composition
from .crud import ae_capture_frame, create_composition, place_precomposition, precompose_layers, switch_composition

__all__ = ["ae_capture_frame", "ae_export_composition", "create_composition", "switch_composition", "place_precomposition", "precompose_layers"]
