import json
import sqlite3
from uuid import uuid4

from model.preference import Preference
from exceptions import PremiereError
from ..default_prompts import DEFAULT_PROMPT_PRESET_ID

from ..connection import read_connection, write_connection


def _record(row: sqlite3.Row) -> Preference:
    fonts = row["allowed_fonts_json"]
    raw_formats = row["ae_export_formats_json"] if "ae_export_formats_json" in row.keys() else "{}"
    formats = json.loads(raw_formats) if isinstance(raw_formats, str) and raw_formats else {}
    return {
        "preference_id": row["preference_id"],
        "allowed_fonts": json.loads(fonts) if fonts is not None else None,
        "prompt_preset_id": row["prompt_preset_id"],
        "ae_export_formats": formats if isinstance(formats, dict) else {},
        "is_current": bool(row["is_current"]),
    }


def list_preferences() -> list[Preference]:
    with read_connection() as connection:
        return [_record(row) for row in connection.execute("SELECT * FROM preferences ORDER BY rowid")]


def get_current_preference() -> Preference:
    with read_connection() as connection:
        row = connection.execute("SELECT * FROM preferences WHERE is_current=1").fetchone()
    if row is None:
        raise sqlite3.DatabaseError("No current preference")
    return _record(row)


def _switch(connection: sqlite3.Connection, preference_id: str) -> Preference | None:
    row = connection.execute("SELECT * FROM preferences WHERE preference_id=?", (preference_id,)).fetchone()
    if row is None:
        return None
    if not row["is_current"]:
        connection.execute("UPDATE preferences SET is_current=0 WHERE is_current=1")
        connection.execute("UPDATE preferences SET is_current=1 WHERE preference_id=?", (preference_id,))
    return {**_record(row), "is_current": True}


def switch_preference(preference_id: str) -> Preference | None:
    with write_connection("preferences") as connection:
        return _switch(connection, preference_id)


def save_preference(
    preference_id: str | None,
    allowed_fonts: list[str] | None,
    prompt_preset_id: str | None = None,
    ae_export_formats: dict[str, str] | None = None,
) -> Preference | None:
    fonts = json.dumps(allowed_fonts, ensure_ascii=False) if allowed_fonts is not None else None
    formats_json = json.dumps(ae_export_formats, ensure_ascii=False) if ae_export_formats is not None else None
    with write_connection("preferences") as connection:
        if prompt_preset_id is not None and not connection.execute("SELECT 1 FROM prompt_presets WHERE prompt_preset_id=?", (prompt_preset_id,)).fetchone():
            raise PremiereError("prompt_preset_not_found", 422, "找不到指定的提示词预设。")
        if preference_id is None:
            preference_id = uuid4().hex
            connection.execute(
                "INSERT INTO preferences (preference_id, allowed_fonts_json, prompt_preset_id, ae_export_formats_json) VALUES (?, ?, ?, ?)",
                (preference_id, fonts, prompt_preset_id or DEFAULT_PROMPT_PRESET_ID, formats_json or "{}"),
            )
        else:
            result = connection.execute(
                "UPDATE preferences SET allowed_fonts_json=?, prompt_preset_id=COALESCE(?, prompt_preset_id), "
                "ae_export_formats_json=COALESCE(?, ae_export_formats_json) WHERE preference_id=?",
                (fonts, prompt_preset_id, formats_json, preference_id),
            )
            if not result.rowcount:
                return None
        return _switch(connection, preference_id)
