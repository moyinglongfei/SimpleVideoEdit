"""Premiere 服务入口。可按业务包查找，也可直接导入常用操作。"""

from . import clip, effect, element, project, script, sequence
from .clip import copy_clip, cut_clip, delete_clip, edit_clip_properties, move_clip, move_clip_to_track, read_clip, set_clip_speed
from .effect import add_clip_effect, add_keyframes, add_transition, list_effects, read_effect_parameters, read_effects
from .element import place_adjustment_layer, place_audio, place_image, place_subtitle, place_text, place_video, register_element
from .project import (
    changes_since, close_project, create_project, get_project_details, list_projects, open_project, organize_assets,
    quit_app, read_project, restart_app, save_project, start_app, switch_project,
)
from .script import create_script, delete_script, edit_script_item, get_script, list_scripts, update_script
from .sequence import capture_frame, create_sequence, switch_sequence

__all__ = [
    # 业务包
    "project",
    "sequence",
    "element",
    "clip",
    "effect",
    "script",
    # 工程
    "create_project",
    "read_project",
    "switch_project",
    "open_project",
    "close_project",
    "start_app",
    "quit_app",
    "restart_app",
    "save_project",
    "organize_assets",
    "list_projects",
    "get_project_details",
    "changes_since",
    # 序列
    "create_sequence",
    "switch_sequence",
    "capture_frame",
    # 元素
    "register_element",
    "place_image",
    "place_video",
    "place_audio",
    "place_text",
    "place_subtitle",
    "place_adjustment_layer",
    # 片段
    "read_clip",
    "move_clip",
    "move_clip_to_track",
    "cut_clip",
    "set_clip_speed",
    "edit_clip_properties",
    "copy_clip",
    "delete_clip",
    # 效果
    "list_effects",
    "read_effects",
    "read_effect_parameters",
    "add_clip_effect",
    "add_transition",
    "add_keyframes",
    # 脚本
    "create_script",
    "get_script",
    "list_scripts",
    "update_script",
    "edit_script_item",
    "delete_script",
]
