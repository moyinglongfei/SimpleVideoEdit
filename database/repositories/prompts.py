import json
import sqlite3
from uuid import uuid4

from exceptions import PremiereError
from model.preference import PromptEntry, PromptEntryDraft, PromptInstructions, PromptPreset, PromptPresetDraft

from ..connection import read_connection, write_connection


def _preset(row: sqlite3.Row) -> PromptPreset:
    return {"prompt_preset_id": row["prompt_preset_id"], "name": row["name"], "prompt_ids": json.loads(row["prompt_ids_json"])}


def list_prompts() -> list[PromptEntry]:
    with read_connection() as connection:
        return [dict(row) for row in connection.execute("SELECT * FROM prompt_entries ORDER BY rowid")]


def list_prompt_presets() -> list[PromptPreset]:
    with read_connection() as connection:
        return [_preset(row) for row in connection.execute("SELECT * FROM prompt_presets ORDER BY rowid")]


def save_prompt(prompt_id: str | None, draft: PromptEntryDraft) -> PromptEntry | None:
    with write_connection("preferences") as connection:
        if prompt_id is None:
            prompt_id = uuid4().hex
            connection.execute("INSERT INTO prompt_entries VALUES (?, ?, ?)", (prompt_id, draft.name, draft.content))
        elif not connection.execute("UPDATE prompt_entries SET name=?, content=? WHERE prompt_id=?",
                                    (draft.name, draft.content, prompt_id)).rowcount:
            return None
        return {"prompt_id": prompt_id, "name": draft.name, "content": draft.content}


def save_prompt_preset(preset_id: str | None, draft: PromptPresetDraft) -> PromptPreset | None:
    with write_connection("preferences") as connection:
        known = {row["prompt_id"] for row in connection.execute("SELECT prompt_id FROM prompt_entries")}
        missing = [prompt_id for prompt_id in draft.prompt_ids if prompt_id not in known]
        if missing:
            raise PremiereError("prompt_not_found", 422, "预设引用了不存在的提示词条目。", details={"prompt_ids": missing})
        ids = json.dumps(draft.prompt_ids, ensure_ascii=False)
        if preset_id is None:
            preset_id = uuid4().hex
            connection.execute("INSERT INTO prompt_presets VALUES (?, ?, ?)", (preset_id, draft.name, ids))
        elif not connection.execute("UPDATE prompt_presets SET name=?, prompt_ids_json=? WHERE prompt_preset_id=?",
                                    (draft.name, ids, preset_id)).rowcount:
            return None
        return {"prompt_preset_id": preset_id, "name": draft.name, "prompt_ids": draft.prompt_ids}


def current_instructions() -> PromptInstructions:
    with read_connection() as connection:
        preference = connection.execute("""
            SELECT p.preference_id, p.prompt_preset_id, s.prompt_ids_json FROM preferences p
            JOIN prompt_presets s ON s.prompt_preset_id=p.prompt_preset_id WHERE p.is_current=1
        """).fetchone()
        if preference is None:
            raise sqlite3.DatabaseError("Current prompt preset not found")
        return {"preference_id": preference["preference_id"], "prompt_preset_id": preference["prompt_preset_id"],
                "instructions": _instructions(_ordered_entries(connection, json.loads(preference["prompt_ids_json"])))}


def _ordered_entries(connection: sqlite3.Connection, ids: list[str]) -> list[PromptEntry]:
    entries = {row["prompt_id"]: dict(row) for row in connection.execute("SELECT * FROM prompt_entries")}
    if any(prompt_id not in entries for prompt_id in ids):
        raise sqlite3.DatabaseError("Prompt preset references missing prompt")
    return [entries[prompt_id] for prompt_id in ids]


def _instructions(entries: list[PromptEntry]) -> str:
    return "\n\n".join(entry["content"] for entry in entries)


def read_prompt(prompt_id: str) -> PromptEntry:
    with read_connection() as connection:
        row = connection.execute("SELECT * FROM prompt_entries WHERE prompt_id=?", (prompt_id,)).fetchone()
        if row is None:
            raise PremiereError("prompt_not_found", 404, "找不到指定的提示词条目。")
        return dict(row)


def prompt_catalog() -> dict:
    with read_connection() as connection:
        current = connection.execute("SELECT preference_id, prompt_preset_id FROM preferences WHERE is_current=1").fetchone()
        if current is None:
            raise sqlite3.DatabaseError("No current preference")
        return {
            **dict(current),
            "presets": [_preset(row) for row in connection.execute("SELECT * FROM prompt_presets ORDER BY rowid")],
            "prompts": [dict(row) for row in connection.execute("SELECT prompt_id, name FROM prompt_entries ORDER BY rowid")],
        }


def read_preset(preset_id: str, *, activate: bool = False) -> dict:
    context = write_connection("preferences") if activate else read_connection()
    with context as connection:
        row = connection.execute("SELECT * FROM prompt_presets WHERE prompt_preset_id=?", (preset_id,)).fetchone()
        if row is None:
            raise PremiereError("prompt_preset_not_found", 404, "找不到指定的提示词预设。")
        preset = _preset(row)
        entries = _ordered_entries(connection, preset["prompt_ids"])
        preference = connection.execute("SELECT preference_id, prompt_preset_id FROM preferences WHERE is_current=1").fetchone()
        if preference is None:
            raise sqlite3.DatabaseError("No current preference")
        if activate:
            connection.execute("UPDATE preferences SET prompt_preset_id=? WHERE preference_id=?",
                               (preset_id, preference["preference_id"]))
        return {**preset, "preference_id": preference["preference_id"],
                "is_current": activate or preference["prompt_preset_id"] == preset_id,
                "instructions": _instructions(entries), "prompts": entries}
