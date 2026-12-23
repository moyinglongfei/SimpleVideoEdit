from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

CREATE_PR_PROJECT = """
    CREATE TABLE IF NOT EXISTS pr_project (
        project_id TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL,
        path TEXT NOT NULL,
        created_at TEXT,
        edited_at TEXT,
        saved_at TEXT,
        script_id TEXT REFERENCES scripts(script_id) ON DELETE SET NULL,
        edit_version INTEGER NOT NULL DEFAULT 0,
        snapshot_json TEXT
    )
"""
CREATE_AE_PROJECT = """
    CREATE TABLE IF NOT EXISTS ae_project (
        project_id TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL,
        path TEXT NOT NULL,
        path_key TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        edited_at TEXT NOT NULL,
        saved_at TEXT,
        snapshot_json TEXT NOT NULL CHECK (json_valid(snapshot_json)),
        script_id TEXT REFERENCES scripts(script_id) ON DELETE SET NULL,
        edit_version INTEGER NOT NULL DEFAULT 0
    )
"""
CREATE_AE_REVISIONS = """
    CREATE TABLE IF NOT EXISTS ae_project_revisions (
        project_id TEXT NOT NULL REFERENCES ae_project(project_id) ON DELETE CASCADE,
        edit_version INTEGER NOT NULL,
        base_version INTEGER NOT NULL,
        source TEXT NOT NULL CHECK (source IN ('agent', 'after_effects')),
        action TEXT NOT NULL,
        created_at TEXT NOT NULL,
        changes_json TEXT NOT NULL CHECK (json_valid(changes_json)),
        PRIMARY KEY (project_id, edit_version)
    )
"""
CREATE_AE_EFFECTS = """
    CREATE TABLE IF NOT EXISTS ae_effect (
        match_name TEXT PRIMARY KEY NOT NULL,
        display_name TEXT NOT NULL,
        category TEXT NOT NULL,
        effect_version TEXT,
        ae_version TEXT NOT NULL,
        synced_at TEXT NOT NULL
    )
"""
CREATE_COMPOSITION = """
    CREATE TABLE IF NOT EXISTS composition (
        project_id TEXT NOT NULL REFERENCES ae_project(project_id) ON DELETE CASCADE,
        comp_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        width INTEGER NOT NULL,
        height INTEGER NOT NULL,
        pixel_aspect REAL NOT NULL,
        duration_seconds REAL NOT NULL,
        frame_rate REAL NOT NULL,
        layer_count INTEGER NOT NULL,
        display_start_seconds REAL NOT NULL,
        drop_frame INTEGER NOT NULL CHECK (drop_frame IN (0, 1)),
        parent_comp_ids TEXT CHECK (
            parent_comp_ids IS NULL OR
            (json_type(parent_comp_ids) = 'array' AND json_array_length(parent_comp_ids) > 0)
        ),
        PRIMARY KEY (project_id, comp_id)
    )
"""
CREATE_FOLDERS = """
    CREATE TABLE IF NOT EXISTS folder (
        project_id TEXT NOT NULL REFERENCES ae_project(project_id) ON DELETE CASCADE,
        folder_id INTEGER NOT NULL,
        parent_folder_id INTEGER,
        name TEXT NOT NULL,
        PRIMARY KEY (project_id, folder_id),
        FOREIGN KEY (project_id, parent_folder_id) REFERENCES folder(project_id, folder_id)
            DEFERRABLE INITIALLY DEFERRED
    )
"""
CREATE_LAYER = """
    CREATE TABLE IF NOT EXISTS layer (
        project_id TEXT NOT NULL,
        comp_id INTEGER NOT NULL,
        layer_id INTEGER NOT NULL,
        layer_index INTEGER NOT NULL CHECK (layer_index >= 1),
        element_id TEXT REFERENCES element(element_id) ON DELETE SET NULL,
        parent_layer_id INTEGER,
        name TEXT NOT NULL,
        kind TEXT NOT NULL,
        in_point_seconds REAL NOT NULL,
        out_point_seconds REAL NOT NULL,
        start_time_seconds REAL NOT NULL,
        stretch_percent REAL NOT NULL,
        opacity_percent REAL,
        source_json TEXT CHECK (source_json IS NULL OR json_valid(source_json)),
        properties_json TEXT NOT NULL CHECK (json_valid(properties_json)),
        effects_json TEXT NOT NULL CHECK (json_valid(effects_json)),
        edited_at TEXT NOT NULL,
        edit_version INTEGER,
        PRIMARY KEY (project_id, comp_id, layer_id),
        FOREIGN KEY (project_id, comp_id) REFERENCES composition(project_id, comp_id) ON DELETE CASCADE
    )
"""
CREATE_LAYER_RELATIONSHIPS = """
    CREATE TABLE IF NOT EXISTS layer_relationship (
        project_id TEXT NOT NULL,
        comp_id INTEGER NOT NULL,
        layer_id INTEGER NOT NULL,
        relation_type TEXT NOT NULL CHECK (relation_type IN ('parent', 'track_matte')),
        target_layer_id INTEGER NOT NULL CHECK (target_layer_id <> layer_id),
        matte_type TEXT CHECK (matte_type IN ('alpha', 'alpha_inverted', 'luma', 'luma_inverted')),
        CHECK ((relation_type = 'track_matte') = (matte_type IS NOT NULL)),
        PRIMARY KEY (project_id, comp_id, layer_id, relation_type),
        FOREIGN KEY (project_id, comp_id, layer_id) REFERENCES layer(project_id, comp_id, layer_id) ON DELETE CASCADE,
        FOREIGN KEY (project_id, comp_id, target_layer_id) REFERENCES layer(project_id, comp_id, layer_id) ON DELETE CASCADE
    )
"""
CREATE_ELEMENTS = """
    CREATE TABLE IF NOT EXISTS element (
        element_id TEXT PRIMARY KEY NOT NULL,
        path TEXT,
        path_key TEXT UNIQUE,
        pr_project_bins_json TEXT NOT NULL,
        kind TEXT NOT NULL,
        source_size_bytes INTEGER,
        source_width INTEGER,
        source_height INTEGER,
        source TEXT,
        analyze TEXT CHECK (analyze IS NULL OR json_type(analyze) = 'text'),
        analysis_data_json TEXT CHECK (analysis_data_json IS NULL OR json_valid(analysis_data_json)),
        registered_project_ids_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        ae_projects TEXT NOT NULL DEFAULT '{}' CHECK (json_type(ae_projects) = 'object')
    )
"""
CREATE_SEQUENCES = """
    CREATE TABLE IF NOT EXISTS sequence (
        project_id TEXT NOT NULL REFERENCES pr_project(project_id) ON DELETE CASCADE,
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
    CREATE TABLE IF NOT EXISTS clip (
        project_id TEXT NOT NULL REFERENCES pr_project(project_id) ON DELETE CASCADE,
        sequence_id TEXT NOT NULL,
        clip_id TEXT NOT NULL,
        element_id TEXT NOT NULL REFERENCES element(element_id) ON DELETE CASCADE,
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
        FOREIGN KEY (project_id, sequence_id) REFERENCES sequence(project_id, sequence_id) ON DELETE CASCADE
    )
"""
CREATE_SCRIPTS = """
    CREATE TABLE IF NOT EXISTS scripts (
        script_id TEXT PRIMARY KEY NOT NULL,
        project_id TEXT NOT NULL,
        project_type TEXT NOT NULL CHECK (project_type IN ('pr', 'ae')),
        name TEXT NOT NULL
    )
"""
SCRIPT_OWNER_TRIGGERS = (
    *(
        f"""
        CREATE TRIGGER IF NOT EXISTS scripts_validate_{name}
        BEFORE {operation} ON scripts
        WHEN (NEW.project_type = 'pr' AND NOT EXISTS (SELECT 1 FROM pr_project WHERE project_id = NEW.project_id))
          OR (NEW.project_type = 'ae' AND NOT EXISTS (SELECT 1 FROM ae_project WHERE project_id = NEW.project_id))
        BEGIN
            SELECT RAISE(ABORT, 'Script project does not exist');
        END
        """
        for name, operation in (("insert", "INSERT"), ("update", "UPDATE OF project_id, project_type"))
    ),
    *(
        f"""
        CREATE TRIGGER IF NOT EXISTS {host}_project_delete_scripts
        AFTER DELETE ON {host}_project
        BEGIN
            DELETE FROM scripts WHERE project_type = '{host}' AND project_id = OLD.project_id;
        END
        """
        for host in ("pr", "ae")
    ),
)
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
        scene_layout_id TEXT REFERENCES scene_layout(scene_layout_id) ON DELETE SET NULL,
        timeline_id TEXT,
        UNIQUE (chapter_id, position)
    )
"""
CREATE_LAYOUT = """
    CREATE TABLE IF NOT EXISTS layout (
        layout_id TEXT PRIMARY KEY NOT NULL,
        scene_layout_id TEXT REFERENCES scene_layout(scene_layout_id) ON DELETE CASCADE,
        layer_order INTEGER CHECK (layer_order >= 1),
        name TEXT NOT NULL,
        vertices_json TEXT NOT NULL CHECK (json_type(vertices_json) = 'array'),
        center_x REAL NOT NULL DEFAULT 0,
        center_y REAL NOT NULL DEFAULT 0,
        vertex_count INTEGER GENERATED ALWAYS AS (json_array_length(vertices_json)) STORED,
        CHECK ((scene_layout_id IS NULL) = (layer_order IS NULL)),
        UNIQUE (scene_layout_id, layer_order)
    )
"""
CREATE_SCENE_LAYOUT = """
    CREATE TABLE IF NOT EXISTS scene_layout (
        scene_layout_id TEXT PRIMARY KEY NOT NULL,
        project_id TEXT NOT NULL,
        comp_id INTEGER,
        sequence_id TEXT,
        CHECK ((comp_id IS NOT NULL) <> (sequence_id IS NOT NULL)),
        FOREIGN KEY (project_id, comp_id) REFERENCES composition(project_id, comp_id) ON DELETE CASCADE,
        FOREIGN KEY (project_id, sequence_id) REFERENCES sequence(project_id, sequence_id) ON DELETE CASCADE
    )
"""
CREATE_LAYOUT_HISTORY = """
    CREATE TABLE IF NOT EXISTS layout_history (
        scene_layout_id TEXT NOT NULL REFERENCES scene_layout(scene_layout_id) ON DELETE CASCADE,
        step INTEGER NOT NULL CHECK (step >= 1),
        is_redo INTEGER NOT NULL CHECK (is_redo IN (0, 1)),
        snapshot_json TEXT NOT NULL CHECK (json_type(snapshot_json) = 'object'),
        PRIMARY KEY (scene_layout_id, is_redo, step)
    )
"""
CREATE_PR_REVISIONS = """
    CREATE TABLE IF NOT EXISTS pr_project_revisions (
        project_id TEXT NOT NULL REFERENCES pr_project(project_id) ON DELETE CASCADE,
        edit_version INTEGER NOT NULL,
        base_version INTEGER NOT NULL,
        source TEXT NOT NULL CHECK (source IN ('agent', 'premiere')),
        action TEXT NOT NULL,
        created_at TEXT NOT NULL,
        changes_json TEXT NOT NULL,
        PRIMARY KEY (project_id, edit_version)
    )
"""
CREATE_BINS = """
    CREATE TABLE IF NOT EXISTS bin (
        project_id TEXT NOT NULL REFERENCES pr_project(project_id) ON DELETE CASCADE,
        bin_id TEXT NOT NULL,
        parent_bin_id TEXT,
        name TEXT NOT NULL,
        PRIMARY KEY (project_id, bin_id),
        FOREIGN KEY (project_id, parent_bin_id) REFERENCES bin(project_id, bin_id)
            DEFERRABLE INITIALLY DEFERRED
    )
"""
CREATE_WORKSPACES = """
    CREATE TABLE IF NOT EXISTS workspaces (
        workspace_id TEXT PRIMARY KEY NOT NULL,
        pr_project_id TEXT REFERENCES pr_project(project_id) ON DELETE SET NULL,
        ae_project_id TEXT REFERENCES ae_project(project_id) ON DELETE SET NULL,
        pr_sequence_id TEXT,
        ae_comp_id INTEGER,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        is_current INTEGER NOT NULL DEFAULT 0 CHECK (is_current IN (0, 1))
    )
"""
WORKSPACES_CURRENT_INDEX = """
    CREATE UNIQUE INDEX IF NOT EXISTS workspaces_single_current
    ON workspaces (is_current) WHERE is_current = 1
"""
CREATE_PROMPT_ENTRIES = """
    CREATE TABLE IF NOT EXISTS prompt_entries (
        prompt_id TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL,
        type TEXT NOT NULL DEFAULT 'system',
        content TEXT NOT NULL
    )
"""
CREATE_PROMPT_PRESETS = """
    CREATE TABLE IF NOT EXISTS prompt_presets (
        prompt_preset_id TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL,
        prompt_ids_json TEXT NOT NULL CHECK (json_type(prompt_ids_json) = 'array')
    )
"""
CREATE_PREFERENCES = """
    CREATE TABLE IF NOT EXISTS preferences (
        preference_id TEXT PRIMARY KEY NOT NULL,
        allowed_fonts_json TEXT CHECK (allowed_fonts_json IS NULL OR json_type(allowed_fonts_json) = 'array'),
        prompt_preset_id TEXT NOT NULL DEFAULT 'default' REFERENCES prompt_presets(prompt_preset_id),
        ae_export_formats_json TEXT NOT NULL DEFAULT '{}' CHECK (json_type(ae_export_formats_json) = 'object'),
        is_current INTEGER NOT NULL DEFAULT 0 CHECK (is_current IN (0, 1))
    )
"""
PREFERENCES_CURRENT_INDEX = """
    CREATE UNIQUE INDEX IF NOT EXISTS preferences_single_current
    ON preferences (is_current) WHERE is_current = 1
"""
CREATE_PR_EFFECTS = """
    CREATE TABLE IF NOT EXISTS pr_effect (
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
    pr_project_id: str | None
    ae_project_id: str | None
    created_at: str
    updated_at: str
    is_current: bool
    pr_sequence_id: str | None = None
    ae_comp_id: int | None = None


@dataclass
class Operation:
    action: str
    started_at: str = field(default_factory=utc_timestamp)
    project_path: str | None = None
    arguments: dict[str, Any] = field(default_factory=dict)
    status: Literal["succeeded", "failed", "save_failed"] = "failed"
    error_code: str | None = "internal_error"
