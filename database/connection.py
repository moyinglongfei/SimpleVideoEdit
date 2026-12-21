import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from sqlite3 import Error as DatabaseError

from core.resource_events import notify_resources
from utils.layout_geometry import polygon_center

DATABASE_PATH = Path(__file__).resolve().parents[1] / "file_permissions.local.sqlite3"


@contextmanager
def read_connection() -> Iterator[sqlite3.Connection]:
    """使用只读连接读取同一事务快照。"""
    with closing(sqlite3.connect(f"{DATABASE_PATH.as_uri()}?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN")
        yield connection


class WriteConnection(sqlite3.Connection):
    resources: set[str]


@contextmanager
def write_connection(*resources: str) -> Iterator[WriteConnection]:
    """仅在事务成功提交后通知受影响的资源。"""
    with closing(sqlite3.connect(DATABASE_PATH, factory=WriteConnection)) as connection:
        connection.resources = set(resources)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
        if connection.total_changes and connection.resources:
            notify_resources(*connection.resources)


def database_exists() -> bool:
    return DATABASE_PATH.is_file()


def table_exists(connection: sqlite3.Connection, name: str) -> bool:
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,),
    ).fetchone() is not None


def initialize_prompt_preferences(connection: sqlite3.Connection) -> None:
    from .default_prompts import DEFAULT_PROMPT_PRESET_ID, DEFAULT_PROMPTS
    from .models import CREATE_PREFERENCES, CREATE_PROMPT_ENTRIES, CREATE_PROMPT_PRESETS, PREFERENCES_CURRENT_INDEX

    connection.execute(CREATE_PROMPT_ENTRIES)
    connection.execute(CREATE_PROMPT_PRESETS)
    connection.executemany("INSERT OR IGNORE INTO prompt_entries (prompt_id, name, content) VALUES (?, ?, ?)", DEFAULT_PROMPTS)
    connection.execute("INSERT OR IGNORE INTO prompt_presets VALUES (?, ?, ?)", (
        DEFAULT_PROMPT_PRESET_ID, "默认 MCP 提示词", json.dumps([item[0] for item in DEFAULT_PROMPTS]),
    ))
    connection.execute(CREATE_PREFERENCES)
    connection.execute(PREFERENCES_CURRENT_INDEX)
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(preferences)")}
    if "prompt_preset_id" not in columns:
        connection.execute("ALTER TABLE preferences ADD COLUMN prompt_preset_id TEXT REFERENCES prompt_presets(prompt_preset_id)")
    connection.execute("UPDATE preferences SET prompt_preset_id=? WHERE prompt_preset_id IS NULL", (DEFAULT_PROMPT_PRESET_ID,))
    connection.execute("""
        INSERT INTO preferences (preference_id, allowed_fonts_json, prompt_preset_id, is_current)
        SELECT 'default', NULL, ?, 1 WHERE NOT EXISTS (SELECT 1 FROM preferences)
    """, (DEFAULT_PROMPT_PRESET_ID,))


def initialize_database() -> None:
    """在同一事务中创建当前结构缺少的表和索引。"""
    from .models import (
        CREATE_COMPOSITION,
        CREATE_AE_EFFECTS,
        CREATE_LAYER,
        CREATE_LAYER_RELATIONSHIPS,
        CREATE_LAYOUT,
        CREATE_LAYOUT_HISTORY,
        CREATE_AE_PROJECT,
        CREATE_AE_REVISIONS,
        CREATE_CHAPTERS,
        CREATE_CLIPS,
        CREATE_DOWNLOAD_CREDENTIALS,
        CREATE_PR_EFFECTS,
        CREATE_ELEMENTS,
        CREATE_OPERATION_LOG,
        CREATE_PR_PROJECT,
        CREATE_BINS,
        CREATE_FOLDERS,
        CREATE_PR_REVISIONS,
        CREATE_SCENE_LAYOUT,
        CREATE_SCRIPT_ITEMS,
        CREATE_SCRIPTS,
        CREATE_SEQUENCES,
        CREATE_WORKSPACES,
        SCRIPT_OWNER_TRIGGERS,
        WORKSPACES_CURRENT_INDEX,
    )

    with write_connection() as connection:
        for statement in (
            CREATE_PR_PROJECT, CREATE_AE_PROJECT, CREATE_AE_REVISIONS, CREATE_COMPOSITION, CREATE_FOLDERS,
            CREATE_ELEMENTS, CREATE_LAYER, CREATE_LAYER_RELATIONSHIPS, CREATE_AE_EFFECTS,
            CREATE_SEQUENCES, CREATE_CLIPS, CREATE_BINS, CREATE_PR_REVISIONS,
            CREATE_SCENE_LAYOUT, CREATE_LAYOUT, CREATE_LAYOUT_HISTORY,
            CREATE_SCRIPTS, CREATE_CHAPTERS, CREATE_SCRIPT_ITEMS, *SCRIPT_OWNER_TRIGGERS,
            CREATE_WORKSPACES, WORKSPACES_CURRENT_INDEX, CREATE_OPERATION_LOG, CREATE_PR_EFFECTS, CREATE_DOWNLOAD_CREDENTIALS,
        ):
            connection.execute(statement)
        initialize_prompt_preferences(connection)
        workspace_columns = {row["name"] for row in connection.execute("PRAGMA table_info(workspaces)")}
        if "pr_sequence_id" not in workspace_columns:
            connection.execute("ALTER TABLE workspaces ADD COLUMN pr_sequence_id TEXT")
        if "ae_comp_id" not in workspace_columns:
            connection.execute("ALTER TABLE workspaces ADD COLUMN ae_comp_id INTEGER")
        connection.execute("UPDATE workspaces SET pr_sequence_id=NULL, ae_comp_id=NULL "
                           "WHERE pr_sequence_id IS NOT NULL OR ae_comp_id IS NOT NULL")
        layout_columns = {row["name"] for row in connection.execute("PRAGMA table_info(layout)")}
        if not {"center_x", "center_y"} <= layout_columns:
            for column in ("center_x", "center_y"):
                if column not in layout_columns:
                    connection.execute(f"ALTER TABLE layout ADD COLUMN {column} REAL NOT NULL DEFAULT 0")
            connection.executemany("UPDATE layout SET center_x=?, center_y=? WHERE layout_id=?", (
                (*polygon_center(json.loads(row["vertices_json"])), row["layout_id"])
                for row in connection.execute("SELECT layout_id, vertices_json FROM layout")
            ))
        if table_exists(connection, "scene_layout_item"):
            connection.execute("ALTER TABLE layout RENAME TO legacy_layout")
            connection.execute(CREATE_LAYOUT)
            connection.execute("""
                INSERT INTO layout (layout_id, scene_layout_id, layer_order, name, vertices_json, center_x, center_y)
                SELECT CASE WHEN ROW_NUMBER() OVER (
                           PARTITION BY l.layout_id ORDER BY i.scene_layout_id, i.position
                       ) = 1 THEN l.layout_id ELSE lower(hex(randomblob(16))) END,
                       i.scene_layout_id, i.position, l.name, l.vertices_json, l.center_x, l.center_y
                FROM legacy_layout AS l LEFT JOIN scene_layout_item AS i USING (layout_id)
            """)
            connection.execute("DROP TABLE scene_layout_item")
            connection.execute("DROP TABLE legacy_layout")
        item_columns = {row["name"] for row in connection.execute("PRAGMA table_info(script_items)")}
        if "scene_layout_id" not in item_columns:
            connection.execute("""
                ALTER TABLE script_items ADD COLUMN scene_layout_id TEXT REFERENCES scene_layout(scene_layout_id) ON DELETE SET NULL
            """)
        if "timeline_id" not in item_columns:
            connection.execute("ALTER TABLE script_items ADD COLUMN timeline_id TEXT")
        if any(row["name"] == "script_item_id" for row in connection.execute("PRAGMA table_info(scene_layout)")):
            connection.execute("""
                UPDATE script_items SET scene_layout_id=(
                    SELECT scene_layout_id FROM scene_layout WHERE scene_layout.script_item_id=script_items.script_item_id
                    ORDER BY rowid DESC LIMIT 1
                ) WHERE scene_layout_id IS NULL AND script_item_id IN (SELECT script_item_id FROM scene_layout)
            """)
            connection.execute("ALTER TABLE scene_layout DROP COLUMN script_item_id")
        connection.execute("""
            INSERT OR IGNORE INTO layer_relationship (project_id, comp_id, layer_id, relation_type, target_layer_id)
            SELECT child.project_id, child.comp_id, child.layer_id, 'parent', parent.layer_id
            FROM layer AS child JOIN layer AS parent
            ON parent.project_id = child.project_id AND parent.comp_id = child.comp_id AND parent.layer_id = child.parent_layer_id
            WHERE child.layer_id <> parent.layer_id
        """)
