from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

CREATE_PROJECTS = """
    CREATE TABLE IF NOT EXISTS projects (
        project_id TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL,
        path TEXT NOT NULL,
        created_at TEXT,
        edited_at TEXT,
        saved_at TEXT,
        script_id TEXT REFERENCES scripts(script_id) ON DELETE SET NULL
    )
"""
CREATE_ELEMENTS = """
    CREATE TABLE IF NOT EXISTS project_elements (
        element_id TEXT PRIMARY KEY NOT NULL,
        path TEXT,
        path_key TEXT UNIQUE,
        project_bins_json TEXT NOT NULL,
        kind TEXT NOT NULL,
        source_size_bytes INTEGER,
        source_width INTEGER,
        source_height INTEGER,
        source TEXT,
        analyze TEXT CHECK (analyze IS NULL OR json_type(analyze) = 'text'),
        analysis_data_json TEXT CHECK (analysis_data_json IS NULL OR json_valid(analysis_data_json)),
        registered_project_ids_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL
    )
"""
CREATE_SEQUENCES = """
    CREATE TABLE IF NOT EXISTS project_sequences (
        project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
        sequence_id TEXT NOT NULL,
        name TEXT,
        width INTEGER,
        height INTEGER,
        timebase TEXT,
        settings_json TEXT NOT NULL DEFAULT '{}',
        PRIMARY KEY (project_id, sequence_id)
    )
"""
CREATE_CLIPS = """
    CREATE TABLE IF NOT EXISTS project_clips (
        project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
        sequence_id TEXT NOT NULL,
        clip_id TEXT NOT NULL,
        element_id TEXT NOT NULL REFERENCES project_elements(element_id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        track_type TEXT NOT NULL,
        track_number INTEGER NOT NULL,
        start_seconds REAL NOT NULL,
        end_seconds REAL NOT NULL,
        start_ticks TEXT NOT NULL,
        end_ticks TEXT NOT NULL,
        source_in_seconds REAL,
        source_out_seconds REAL,
        source_in_ticks TEXT,
        source_out_ticks TEXT,
        opacity_percent REAL,
        properties_json TEXT NOT NULL,
        effect_ids_json TEXT NOT NULL DEFAULT '[]',
        transition_effect_ids_json TEXT NOT NULL DEFAULT '[]',
        edited_at TEXT NOT NULL,
        edit_version INTEGER NOT NULL,
        PRIMARY KEY (project_id, sequence_id, clip_id),
        FOREIGN KEY (project_id, sequence_id) REFERENCES project_sequences(project_id, sequence_id) ON DELETE CASCADE
    )
"""
CREATE_SCRIPTS = """
    CREATE TABLE IF NOT EXISTS scripts (
        script_id TEXT PRIMARY KEY NOT NULL,
        project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
        name TEXT NOT NULL
    )
"""
CREATE_CHAPTERS = """
    CREATE TABLE IF NOT EXISTS chapters (
        chapter_id TEXT PRIMARY KEY NOT NULL,
        script_id TEXT NOT NULL REFERENCES scripts(script_id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        position INTEGER NOT NULL CHECK (position >= 1),
        UNIQUE (script_id, position)
    )
"""
CREATE_SCRIPT_ITEMS = """
    CREATE TABLE IF NOT EXISTS script_items (
        script_item_id TEXT PRIMARY KEY NOT NULL,
        chapter_id TEXT NOT NULL REFERENCES chapters(chapter_id) ON DELETE CASCADE,
        position INTEGER NOT NULL CHECK (position >= 1),
        text TEXT NOT NULL,
        type TEXT NOT NULL,
        start_seconds REAL NOT NULL,
        end_seconds REAL NOT NULL,
        start_ticks TEXT NOT NULL,
        end_ticks TEXT NOT NULL,
        audio_element_ids_json TEXT NOT NULL CHECK (json_type(audio_element_ids_json) = 'array'),
        other_element_ids_json TEXT NOT NULL CHECK (json_type(other_element_ids_json) = 'array'),
        UNIQUE (chapter_id, position)
    )
"""
CREATE_REVISIONS = """
    CREATE TABLE IF NOT EXISTS project_revisions (
        project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
        edit_version INTEGER NOT NULL,
        base_version INTEGER NOT NULL,
        source TEXT NOT NULL CHECK (source IN ('agent', 'premiere')),
        action TEXT NOT NULL,
        created_at TEXT NOT NULL,
        changes_json TEXT NOT NULL,
        PRIMARY KEY (project_id, edit_version)
    )
"""
CREATE_PROJECT_BINS = """
    CREATE TABLE IF NOT EXISTS project_bins (
        project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
        bin_id TEXT NOT NULL,
        parent_bin_id TEXT,
        name TEXT NOT NULL,
        PRIMARY KEY (project_id, bin_id),
        FOREIGN KEY (project_id, parent_bin_id) REFERENCES project_bins(project_id, bin_id)
            DEFERRABLE INITIALLY DEFERRED
    )
"""
CREATE_WORKSPACES = """
    CREATE TABLE IF NOT EXISTS workspaces (
        workspace_id TEXT PRIMARY KEY NOT NULL,
        project_id TEXT REFERENCES projects(project_id) ON DELETE SET NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        is_current INTEGER NOT NULL DEFAULT 0 CHECK (is_current IN (0, 1))
    )
"""
WORKSPACES_CURRENT_INDEX = """
    CREATE UNIQUE INDEX IF NOT EXISTS workspaces_single_current
    ON workspaces (is_current) WHERE is_current = 1
"""
CREATE_EFFECTS = """
    CREATE TABLE IF NOT EXISTS effects (
        category TEXT NOT NULL CHECK (category IN ('video_effect', 'video_transition')),
        name TEXT NOT NULL,
        premiere_version TEXT NOT NULL,
        synced_at TEXT NOT NULL,
        PRIMARY KEY (category, name)
    )
"""
CREATE_OPERATION_LOG = """
    CREATE TABLE IF NOT EXISTS operation_log (
        id INTEGER PRIMARY KEY,
        action TEXT NOT NULL,
        project_path TEXT,
        arguments_json TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('succeeded', 'failed', 'save_failed')),
        error_code TEXT,
        started_at TEXT NOT NULL,
        finished_at TEXT NOT NULL
    )
"""
CREATE_DOWNLOAD_CREDENTIALS = """
    CREATE TABLE IF NOT EXISTS download_credentials (
        provider TEXT PRIMARY KEY NOT NULL,
        cookie_ciphertext BLOB NOT NULL
            CHECK (typeof(cookie_ciphertext) = 'blob' AND length(cookie_ciphertext) > 0),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
"""


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@dataclass(frozen=True, slots=True)
class Workspace:
    workspace_id: str
    project_id: str | None
    created_at: str
    updated_at: str
    is_current: bool


@dataclass
class Operation:
    action: str
    started_at: str = field(default_factory=utc_timestamp)
    project_path: str | None = None
    arguments: dict[str, Any] = field(default_factory=dict)
    status: Literal["succeeded", "failed", "save_failed"] = "failed"
    error_code: str | None = "internal_error"
