import json
import sqlite3
from uuid import uuid4

from exceptions import PremiereError
from model.workspace import ProjectType
from utils.time import TICKS_PER_SECOND

from ..connection import read_connection, write_connection
from .workspaces import require_current_project


_ASSET_COLUMNS = {"pr": "pr_project_bins_json", "ae": "ae_projects"}


def _validate_elements(connection: sqlite3.Connection, project_id: str, items: list[tuple[int, dict]],
                       project_type: ProjectType) -> None:
    fields = (("audio_element_ids", True), ("other_element_ids", False))
    ids = set()
    for _, item in items:
        ids.update(item.get("audio_element_ids", ()))
        ids.update(item.get("other_element_ids", ()))
    if not ids:
        return
    kinds = dict(connection.execute(f"""
        SELECT e.element_id, e.kind FROM json_each(?) AS requested
        JOIN element AS e ON e.element_id=requested.value
        WHERE EXISTS (SELECT 1 FROM json_each(e.{_ASSET_COLUMNS[project_type]}) AS p WHERE p.key=?)
        AND (? <> 'ae' OR e.path IS NOT NULL)
    """, (json.dumps(sorted(ids)), project_id, project_type)))

    for chapter_position, item in items:
        for field, audio in fields:
            for element_id in item.get(field, ()):
                details = {
                    "chapter_position": chapter_position, "position": item["position"],
                    "element_id": element_id, "field": field,
                }
                if element_id not in kinds:
                    raise PremiereError("chapter_element_not_found", 422, "当前工程中找不到脚本条目引用的素材。", details=details)
                if (kinds[element_id] == "audio") != audio:
                    raise PremiereError("chapter_element_type_mismatch", 422, "素材类型与条目引用分组不一致。", details=details)


def _write_chapters(connection: sqlite3.Connection, project_id: str, script_id: str, chapters: list[dict],
                    project_type: ProjectType) -> None:
    items = [(chapter["position"], item) for chapter in chapters for item in chapter["items"]]
    _validate_elements(connection, project_id, items, project_type)
    for chapter in chapters:
        chapter_id = uuid4().hex
        connection.execute(
            "INSERT INTO chapters (chapter_id, script_id, position, name) VALUES (?, ?, ?, ?)",
            (chapter_id, script_id, chapter["position"], chapter["name"]),
        )
        connection.executemany("""
            INSERT INTO script_items (
                script_item_id, chapter_id, position, text, type, start_seconds, end_seconds,
                start_ticks, end_ticks, audio_element_ids_json, other_element_ids_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            (uuid4().hex, chapter_id, item["position"], item["text"], item["type"],
             item["start_seconds"], item["end_seconds"], item["start_ticks"], item["end_ticks"],
             json.dumps(item["audio_element_ids"]), json.dumps(item["other_element_ids"]))
            for item in chapter["items"]
        ))


def read_scripts(connection: sqlite3.Connection, project_id: str, script_id: str | None = None, *,
                 project_type: ProjectType = "pr") -> list[dict]:
    """按工程读取脚本树，附带有序的章节和条目 ID。"""
    scope = (project_id, project_type, script_id, script_id)
    scripts = {
        row["script_id"]: {**dict(row), "chapter_ids": [], "chapters": []}
        for row in connection.execute("""
            SELECT * FROM scripts
            WHERE project_id=? AND project_type=? AND (? IS NULL OR script_id=?) ORDER BY rowid DESC
        """, scope)
    }
    if not scripts:
        return []

    native_ids = set()
    if project_type == "ae":
        native_ids = {row[0] for row in connection.execute("SELECT element_id FROM element WHERE path IS NULL")}
    chapters = {}
    for row in connection.execute("""
        SELECT c.* FROM chapters AS c JOIN scripts AS s USING (script_id)
        WHERE s.project_id=? AND s.project_type=? AND (? IS NULL OR s.script_id=?) ORDER BY c.position
    """, scope):
        chapter_id = row["chapter_id"]
        script = scripts[row["script_id"]]
        chapter = {**dict(row), "script_item_ids": [], "items": []}
        chapters[chapter_id] = chapter
        script["chapter_ids"].append(chapter_id)
        script["chapters"].append(chapter)

    for row in connection.execute("""
        SELECT i.* FROM script_items AS i JOIN chapters AS c USING (chapter_id)
        JOIN scripts AS s USING (script_id)
        WHERE s.project_id=? AND s.project_type=? AND (? IS NULL OR s.script_id=?) ORDER BY i.position
    """, scope):
        item = dict(row)
        for field in ("audio_element_ids", "other_element_ids"):
            ids = json.loads(item.pop(f"{field}_json"))
            item[field] = [element_id for element_id in ids if element_id not in native_ids]
        chapter = chapters[item["chapter_id"]]
        chapter["script_item_ids"].append(item["script_item_id"])
        chapter["items"].append(item)
    return list(scripts.values())


def insert_script(project_id: str, name: str, chapters: list[dict], *, project_type: ProjectType = "pr") -> dict:
    script_id = uuid4().hex
    with write_connection() as connection:
        require_current_project(connection, project_id, project_type=project_type)
        connection.execute("INSERT INTO scripts (project_id, project_type, script_id, name) VALUES (?, ?, ?, ?)",
                           (project_id, project_type, script_id, name))
        _write_chapters(connection, project_id, script_id, chapters, project_type)
        connection.execute(f"UPDATE {project_type}_project SET script_id=? WHERE project_id=?", (script_id, project_id))
        return read_scripts(connection, project_id, script_id, project_type=project_type)[0]


def list_scripts(project_id: str, *, project_type: ProjectType = "pr") -> list[dict]:
    with read_connection() as connection:
        return read_scripts(connection, project_id, project_type=project_type)


def get_script(project_id: str, script_id: str, *, project_type: ProjectType = "pr") -> dict | None:
    with read_connection() as connection:
        return next(iter(read_scripts(connection, project_id, script_id, project_type=project_type)), None)


def workspace_scripts() -> dict:
    """读取工作间关联的 PR、AE 脚本及当前脚本 ID。"""
    result = {}
    with read_connection() as connection:
        workspace = connection.execute("SELECT * FROM workspaces WHERE is_current=1").fetchone()
        for project_type in ("pr", "ae"):
            project_id = workspace[f"{project_type}_project_id"] if workspace is not None else None
            project = connection.execute(f"SELECT script_id FROM {project_type}_project WHERE project_id=?",
                                         (project_id,)).fetchone() if project_id is not None else None
            result[project_type] = {
                "project_id": project_id, "script_id": project["script_id"] if project is not None else None,
                "scripts": read_scripts(connection, project_id, project_type=project_type) if project is not None else [],
            }
    return result


def get_script_context(project_id: str) -> dict:
    """为脚本规划返回当前脚本和可引用的素材 ID。"""
    with read_connection() as connection:
        row = connection.execute("SELECT script_id FROM pr_project WHERE project_id=?", (project_id,)).fetchone()
        script = None
        if row is not None and row["script_id"] is not None:
            script = next(iter(read_scripts(connection, project_id, row["script_id"])), None)
        assets = [dict(asset) for asset in connection.execute("""
            SELECT e.element_id, e.path, e.kind, e.source, json_extract(e.analyze, '$') AS analyze FROM element AS e
            WHERE EXISTS (SELECT 1 FROM json_each(e.pr_project_bins_json) AS p WHERE p.key=?)
            ORDER BY e.path, e.element_id
        """, (project_id,))]
    return {"script": script, "script_assets": assets}


def replace_script(project_id: str, script_id: str, name: str, chapters: list[dict], *,
                   project_type: ProjectType = "pr") -> dict | None:
    with write_connection() as connection:
        changed = connection.execute("UPDATE scripts SET name=? WHERE project_id=? AND project_type=? AND script_id=?",
                                     (name, project_id, project_type, script_id))
        if not changed.rowcount:
            return None
        connection.execute("DELETE FROM chapters WHERE script_id=?", (script_id,))
        _write_chapters(connection, project_id, script_id, chapters, project_type)
        return read_scripts(connection, project_id, script_id, project_type=project_type)[0]


def _retime_following_items(connection: sqlite3.Connection, item: sqlite3.Row, duration_ticks: int) -> None:
    following = connection.execute("""
        SELECT i.script_item_id, i.start_ticks, i.end_ticks FROM script_items AS i
        JOIN chapters AS c USING (chapter_id)
        WHERE c.script_id=? AND (c.position>? OR (c.position=? AND i.position>=?))
        ORDER BY c.position, i.position
    """, (item["script_id"], item["chapter_position"], item["chapter_position"], item["position"])).fetchall()
    start = int(item["start_ticks"])
    times = []
    try:
        for row in following:
            duration = duration_ticks if row["script_item_id"] == item["script_item_id"] else int(row["end_ticks"]) - int(row["start_ticks"])
            end = start + duration
            times.append((start / TICKS_PER_SECOND, end / TICKS_PER_SECOND, str(start), str(end), row["script_item_id"]))
            start = end
    except OverflowError:
        raise PremiereError("chapter_time_out_of_range", 422, "脚本累计时长超出可存储的范围。") from None

    connection.executemany("""
        UPDATE script_items SET start_seconds=?, end_seconds=?, start_ticks=?, end_ticks=? WHERE script_item_id=?
    """, times)


def patch_script_item(project_id: str, script_item_id: str, changes: dict, duration_ticks: int | None, *,
                      project_type: ProjectType = "pr", require_current: bool = True) -> dict:
    with write_connection() as connection:
        if require_current:
            require_current_project(connection, project_id, project_type=project_type)
        item = connection.execute("""
            SELECT i.script_item_id, i.position, i.start_ticks, i.end_ticks, c.script_id, c.position AS chapter_position
            FROM script_items AS i JOIN chapters AS c USING (chapter_id) JOIN scripts AS s USING (script_id)
            WHERE s.project_id=? AND s.project_type=? AND i.script_item_id=?
        """, (project_id, project_type, script_item_id)).fetchone()
        if item is None:
            raise PremiereError("script_item_not_found", 404, "当前工程中找不到指定的脚本条目。")

        text, item_type = changes.get("text"), changes.get("type")
        assets = {}
        for field in ("audio_element_ids", "other_element_ids"):
            if field in changes:
                assets[field] = list(dict.fromkeys(changes[field]))
        if assets:
            _validate_elements(connection, project_id, [(item["chapter_position"], {**assets, "position": item["position"]})], project_type)
        if text is not None or item_type is not None or assets:
            connection.execute("""
                UPDATE script_items SET text=COALESCE(?, text), type=COALESCE(?, type),
                    audio_element_ids_json=COALESCE(?, audio_element_ids_json),
                    other_element_ids_json=COALESCE(?, other_element_ids_json) WHERE script_item_id=?
            """, (text, item_type, json.dumps(assets["audio_element_ids"]) if "audio_element_ids" in assets else None,
                  json.dumps(assets["other_element_ids"]) if "other_element_ids" in assets else None, script_item_id))
        if duration_ticks is not None and duration_ticks != int(item["end_ticks"]) - int(item["start_ticks"]):
            _retime_following_items(connection, item, duration_ticks)
        return {**read_scripts(connection, project_id, item["script_id"], project_type=project_type)[0], "script_item_id": script_item_id}


def delete_script(project_id: str, script_id: str, *, project_type: ProjectType = "pr") -> bool:
    with write_connection() as connection:
        result = connection.execute("DELETE FROM scripts WHERE project_id=? AND project_type=? AND script_id=?",
                                    (project_id, project_type, script_id))
        if result.rowcount:
            connection.execute(f"""
                UPDATE {project_type}_project SET script_id=(
                    SELECT script_id FROM scripts WHERE project_id=? AND project_type=? ORDER BY rowid DESC LIMIT 1
                ) WHERE project_id=? AND script_id IS NULL
            """, (project_id, project_type, project_id))
        return result.rowcount > 0


def script_element_ids(connection: sqlite3.Connection, project_id: str, *, project_type: ProjectType = "pr") -> set[str]:
    """工程同步时保留脚本仍在引用的素材。"""
    return {row[0] for row in connection.execute("""
        WITH project_items AS (
            SELECT i.audio_element_ids_json, i.other_element_ids_json
            FROM script_items AS i JOIN chapters AS c USING (chapter_id)
            JOIN scripts AS s USING (script_id) WHERE s.project_id=? AND s.project_type=?
        )
        SELECT audio.value FROM project_items JOIN json_each(audio_element_ids_json) AS audio
        UNION
        SELECT other.value FROM project_items JOIN json_each(other_element_ids_json) AS other
    """, (project_id, project_type))}
