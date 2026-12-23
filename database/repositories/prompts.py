import json
import sqlite3
from uuid import uuid4

from exceptions import PremiereError
from model.preference import PromptEntry, PromptEntryDraft, PromptInstructions, PromptPreset, PromptPresetDraft

from ..connection import read_connection, write_connection
from ..default_prompts import BUILTIN_PROMPT_TYPES


def _preset(row: sqlite3.Row) -> PromptPreset:
    return {"prompt_preset_id": row["prompt_preset_id"], "name": row["name"], "prompt_ids": json.loads(row["prompt_ids_json"])}


def list_prompts() -> list[PromptEntry]:
    with read_connection() as connection:
        return [dict(row) for row in connection.execute("SELECT prompt_id, name, type, content FROM prompt_entries ORDER BY rowid")]


def list_prompt_presets() -> list[PromptPreset]:
    with read_connection() as connection:
        return [_preset(row) for row in connection.execute("SELECT * FROM prompt_presets ORDER BY rowid")]


def save_prompt(prompt_id: str | None, draft: PromptEntryDraft) -> PromptEntry | None:
    with write_connection("preferences") as connection:
        if prompt_id is None:
            prompt_id = uuid4().hex
            connection.execute(
                "INSERT INTO prompt_entries (prompt_id, name, type, content) VALUES (?, ?, ?, ?)",
                (prompt_id, draft.name, draft.type, draft.content),
            )
        elif not connection.execute(
            "UPDATE prompt_entries SET name=?, type=?, content=? WHERE prompt_id=?",
            (draft.name, draft.type, draft.content, prompt_id),
        ).rowcount:
            return None
        return {"prompt_id": prompt_id, "name": draft.name, "type": draft.type, "content": draft.content}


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
        entries = _ordered_entries(connection, json.loads(preference["prompt_ids_json"]))
        instructions, pr_instructions, ae_instructions = _compose_instructions(entries)
        return {
            "preference_id": preference["preference_id"],
            "prompt_preset_id": preference["prompt_preset_id"],
            "instructions": instructions,
            "pr_instructions": pr_instructions,
            "ae_instructions": ae_instructions,
        }


def _ordered_entries(connection: sqlite3.Connection, ids: list[str]) -> list[PromptEntry]:
    entries = {
        row["prompt_id"]: dict(row)
        for row in connection.execute("SELECT prompt_id, name, type, content FROM prompt_entries")
    }
    if any(prompt_id not in entries for prompt_id in ids):
        raise sqlite3.DatabaseError("Prompt preset references missing prompt")
    return [entries[prompt_id] for prompt_id in ids]


def _join_content(entries: list[PromptEntry]) -> str:
    return "\n\n".join(entry["content"] for entry in entries)


def _compose_instructions(entries: list[PromptEntry]) -> tuple[str, str, str]:
    system_entries = [entry for entry in entries if entry["type"] == "system"]
    pr_entries = [entry for entry in entries if entry["type"] == "pr"]
    ae_entries = [entry for entry in entries if entry["type"] == "ae"]
    other_entries = [entry for entry in entries if entry["type"] not in BUILTIN_PROMPT_TYPES]

    sections = [entry["content"] for entry in system_entries]
    summary_parts: list[str] = []
    auto_entries = [*pr_entries, *ae_entries]
    if auto_entries:
        auto_titles = "、".join(f'{entry["name"]} ({entry["type"]})' for entry in auto_entries)
        summary_parts.append(f"首次读取对应工程自动附带：{auto_titles}")
    if other_entries:
        other_titles = "、".join(
            f'{entry["name"]} (prompt_id={entry["prompt_id"]}, type={entry["type"]})' for entry in other_entries
        )
        summary_parts.append(f"按需用 read_prompt 读取：{other_titles}")
    if summary_parts:
        sections.append("本预设其他提示词：" + "；".join(summary_parts) + "。")

    return "\n\n".join(sections), _join_content(pr_entries), _join_content(ae_entries)


def read_prompt(prompt_id: str) -> PromptEntry:
    with read_connection() as connection:
        row = connection.execute(
            "SELECT prompt_id, name, type, content FROM prompt_entries WHERE prompt_id=?", (prompt_id,),
        ).fetchone()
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
            "prompts": [
                dict(row) for row in connection.execute("SELECT prompt_id, name, type FROM prompt_entries ORDER BY rowid")
            ],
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
        instructions, pr_instructions, ae_instructions = _compose_instructions(entries)
        return {
            **preset,
            "preference_id": preference["preference_id"],
            "is_current": activate or preference["prompt_preset_id"] == preset_id,
            "instructions": instructions,
            "pr_instructions": pr_instructions,
            "ae_instructions": ae_instructions,
            "prompts": entries,
        }
