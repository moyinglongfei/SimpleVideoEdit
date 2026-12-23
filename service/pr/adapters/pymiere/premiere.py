from pathlib import Path

from utils.time import read_time_jsx

JSX_DIR = Path(__file__).resolve().parent / "jsx"


def read_premiere_script(name: str) -> str:
    """从 Pymiere 的 JSX 目录加载 ExtendScript。"""
    return (JSX_DIR / name).read_text(encoding="utf-8")


CREATE_PROJECT_SCRIPT = read_premiere_script("pr_create_project.jsx")
SAVE_PROJECT_SCRIPT = read_premiere_script("pr_save_project.jsx")
SWITCH_PROJECT_SCRIPT = read_premiere_script("switch_project.jsx")
RELINK_MEDIA_SCRIPT = read_premiere_script("relink_media.jsx")
ORGANIZE_SCRIPT = read_premiere_script("organize_assets.jsx")
_TIME_JSX = read_time_jsx()
SNAPSHOT_SCRIPT = _TIME_JSX + "\n" + read_premiere_script("project_snapshot.jsx")
LIFECYCLE_SCRIPT = read_premiere_script("premiere_lifecycle.jsx").replace("// __SNAPSHOT_SCRIPT__", SNAPSHOT_SCRIPT, 1)
CREATE_SEQUENCE_SCRIPT = read_premiere_script("create_sequence.jsx")
SWITCH_SEQUENCE_SCRIPT = read_premiere_script("switch_sequence.jsx")
CAPTURE_FRAME_SCRIPT = read_premiere_script("pr_capture_frame.jsx").replace("// __TIME_JSX__", _TIME_JSX, 1)
EXPORT_SEQUENCE_SCRIPT = read_premiere_script("export_sequence.jsx")
EFFECTS_SCRIPT = read_premiere_script("pr_read_effects.jsx")
ELEMENT_SCRIPT = read_premiere_script("premiere_element.jsx")
CLIP_TARGET_SCRIPT = _TIME_JSX + "\n" + read_premiere_script("premiere_clip_target.jsx")
CLIP_SHARED_SCRIPT = read_premiere_script("premiere_clip_shared.jsx")
QE_CLIP_SCRIPT = read_premiere_script("premiere_clip_operations.jsx")
CLIP_TIMELINE_SCRIPT = read_premiere_script("premiere_clip_timeline.jsx")
CLIP_EDIT_SCRIPT = read_premiere_script("premiere_clip_edit.jsx")
WATCH_STATE = read_premiere_script("watch_state.jsx")
READ_SNAPSHOT = read_premiere_script("read_snapshot.jsx").replace("// __SNAPSHOT_SCRIPT__", SNAPSHOT_SCRIPT, 1)
ACTIVE_PROJECT_SCRIPT = read_premiere_script("get_active_project.jsx")
BATCH_GUARD_SCRIPT = read_premiere_script("batch_guard.jsx").replace("// __SNAPSHOT_SCRIPT__", SNAPSHOT_SCRIPT, 1)
REVISION_GUARD_SCRIPT = read_premiere_script("revision_guard.jsx").replace("// __SNAPSHOT_SCRIPT__", SNAPSHOT_SCRIPT, 1)
