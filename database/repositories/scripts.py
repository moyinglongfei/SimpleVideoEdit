import json
import sqlite3
from collections.abc import Iterable
from uuid import uuid4

from exceptions import AfterEffectsError, PremiereError
from model.workspace import ProjectType
from utils.time import ticks_to_seconds

from ..connection import read_connection, write_connection
from .script_timelines import attach_timeline_materials, project_timelines, require_script_timeline, resolve_script_timeline_id
from .workspaces import require_current_project


def _validate_scene_layouts(connection: sqlite3.Connection, ids: Iterable[str | None]) -> None:
    requested = sorted({layout_id for layout_id in ids if layout_id is not None})
    if not requested:
        return
    missing = connection.execute("""
        SELECT requested.value FROM json_each(?) AS requested
        LEFT JOIN scene_layout AS scene ON scene.scene_layout_id=requested.value
        WHERE scene.scene_layout_id IS NULL LIMIT 1
    """, (json.dumps(requested),)).fetchone()
    if missing is not None:
        raise PremiereError("scene_layout_not_found", 422, "找不到指定的画面布局。", details={"scene_layout_id": missing[0]})


def _write_chapters(connection: sqlite3.Connection, project_id: str, script_id: str, chapters: list[dict],
                    project_type: ProjectType) -> None:
    items = [item for chapter in chapters for item in chapter["items"]]
    _validate_scene_layouts(connection, (item["scene_layout_id"] for item in items))
    if any(item["timeline_id"] is not None for item in items):
        timelines = project_timelines(connection, project_id, project_type)
        for item in items:
            require_script_timeline(timelines, item["timeline_id"])
    for chapter in chapters:
        chapter_id = uuid4().hex
        connection.execute(
            "INSERT INTO chapters (chapter_id, script_id, position, name) VALUES (?, ?, ?, ?)",
            (chapter_id, script_id, chapter["position"], chapter["name"]),
        )
        connection.executemany("""
            INSERT INTO script_items (
                script_item_id, chapter_id, position, text, type, start_seconds, end_seconds,
                start_ticks, end_ticks, audio_element_ids_json, other_element_ids_json, scene_layout_id, timeline_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', '[]', ?, ?)
        """, (
            (uuid4().hex, chapter_id, item["position"], item["text"], item["type"],
             item["start_seconds"], item["end_seconds"], item["start_ticks"], item["end_ticks"],
             item["scene_layout_id"], item["timeline_id"])
            for item in chapter["items"]
        ))


def _read_scene_layouts(connection: sqlite3.Connection, ids: set[str]) -> dict:
    if not ids:
        return {}
    scenes = {}
    for row in connection.execute("""
        SELECT scene.*, COALESCE(c.width, q.width) AS width, COALESCE(c.height, q.height) AS height,
               region.layer_order, region.layout_id, region.name, region.vertices_json, region.vertex_count,
               region.center_x, region.center_y
        FROM json_each(?) AS requested JOIN scene_layout AS scene ON scene.scene_layout_id=requested.value
        LEFT JOIN composition AS c ON c.project_id=scene.project_id AND c.comp_id=scene.comp_id
        LEFT JOIN sequence AS q ON q.project_id=scene.project_id AND q.sequence_id=scene.sequence_id
        LEFT JOIN layout AS region ON region.scene_layout_id=scene.scene_layout_id
        ORDER BY scene.scene_layout_id, region.layer_order
    """, (json.dumps(sorted(ids)),)):
        scene_id = row["scene_layout_id"]
        if scene_id not in scenes:
            scenes[scene_id] = {key: row[key] for key in ("scene_layout_id", "project_id", "comp_id", "sequence_id", "width", "height")}
            scenes[scene_id]["layouts"] = []
        if row["layout_id"] is not None:
            scenes[scene_id]["layouts"].append({
                "layout_id": row["layout_id"], "name": row["name"], "layer_order": row["layer_order"],
                "vertices": json.loads(row["vertices_json"]), "vertex_count": row["vertex_count"],
                "center_x": row["center_x"], "center_y": row["center_y"],
            })
    return scenes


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

    items = []
    for row in connection.execute("""
        SELECT i.* FROM script_items AS i JOIN chapters AS c USING (chapter_id)
        JOIN scripts AS s USING (script_id)
        WHERE s.project_id=? AND s.project_type=? AND (? IS NULL OR s.script_id=?) ORDER BY i.position
    """, scope):
        item = dict(row)
        item["scene_layout"] = None
        for field in ("audio_element_ids", "other_element_ids"):
            ids = json.loads(item.pop(f"{field}_json"))
            item[f"planned_{field}"] = [element_id for element_id in ids if element_id not in native_ids]
        chapter = chapters[item["chapter_id"]]
        chapter["script_item_ids"].append(item["script_item_id"])
        chapter["items"].append(item)
        items.append(item)
    scenes = _read_scene_layouts(connection, {item["scene_layout_id"] for item in items if item["scene_layout_id"] is not None})
    for item in items:
        item["scene_layout"] = scenes.get(item["scene_layout_id"])
    attach_timeline_materials(connection, project_id, project_type, items)
    return list(scripts.values())


def insert_script(project_id: str, name: str, chapters: list[dict], *, project_type: ProjectType = "pr",
                  require_current: bool = True) -> dict:
    script_id = uuid4().hex
    with write_connection(f"scripts:{project_type}:{project_id}") as connection:
        if require_current:
            require_current_project(connection, project_id, project_type=project_type)
        elif connection.execute(f"SELECT 1 FROM {project_type}_project WHERE project_id=?", (project_id,)).fetchone() is None:
            raise PremiereError("project_not_found", 404, "找不到该工程。")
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


def get_script_item_placement(project_id: str, script_item_id: str, *, project_type: ProjectType) -> dict:
    error = PremiereError if project_type == "pr" else AfterEffectsError
    with read_connection() as connection:
        require_current_project(connection, project_id, project_type=project_type)
        row = connection.execute("""
            SELECT i.start_ticks, i.end_ticks, i.timeline_id, scene.project_id AS canvas_project_id,
                   scene.sequence_id, scene.comp_id
            FROM script_items AS i JOIN chapters AS c USING (chapter_id) JOIN scripts AS s USING (script_id)
            LEFT JOIN scene_layout AS scene ON scene.scene_layout_id=i.scene_layout_id
            WHERE s.project_id=? AND s.project_type=? AND i.script_item_id=?
        """, (project_id, project_type, script_item_id)).fetchone()
        if row is None:
            raise error("script_item_not_found", 404, "当前工作间的目标工程中找不到指定的脚本条目。")
        item = dict(row)
        item["scene_layout"] = {"project_id": row["canvas_project_id"], "sequence_id": row["sequence_id"], "comp_id": row["comp_id"]}
        timelines = project_timelines(connection, project_id, project_type)
        timeline_id = resolve_script_timeline_id(item, timelines, project_id, project_type)
        if timeline_id is not None and timeline_id not in timelines:
            raise error("script_timeline_not_found", 422, "脚本条目关联的时间轴已不存在。")
        start, end = int(row["start_ticks"]), int(row["end_ticks"])
        return {"timeline_id": timeline_id, "placement_seconds": ticks_to_seconds(start),
                "duration_seconds": ticks_to_seconds(end - start)}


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
    with write_connection(f"scripts:{project_type}:{project_id}") as connection:
        changed = connection.execute("UPDATE scripts SET name=? WHERE project_id=? AND project_type=? AND script_id=?",
                                     (name, project_id, project_type, script_id))
        if not changed.rowcount:
            return None
        connection.execute("DELETE FROM chapters WHERE script_id=?", (script_id,))
        _write_chapters(connection, project_id, script_id, chapters, project_type)
        return read_scripts(connection, project_id, script_id, project_type=project_type)[0]


def _retime_following_items(connection: sqlite3.Connection, item: sqlite3.Row | dict, duration_ticks: int) -> None:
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
            times.append((ticks_to_seconds(start), ticks_to_seconds(end), str(start), str(end), row["script_item_id"]))
            start = end
    except OverflowError:
        raise PremiereError("chapter_time_out_of_range", 422, "脚本累计时长超出可存储的范围。") from None

    connection.executemany("""
        UPDATE script_items SET start_seconds=?, end_seconds=?, start_ticks=?, end_ticks=? WHERE script_item_id=?
    """, times)


def append_script_item(project_id: str, chapter_id: str, draft: dict, duration_ticks: int, *,
                       project_type: ProjectType) -> dict:
    with write_connection(f"scripts:{project_type}:{project_id}") as connection:
        chapter = connection.execute("""
            SELECT c.script_id, c.position FROM chapters AS c JOIN scripts AS s USING (script_id)
            WHERE c.chapter_id=? AND s.project_id=? AND s.project_type=?
        """, (chapter_id, project_id, project_type)).fetchone()
        if chapter is None:
            raise PremiereError("script_chapter_not_found", 404, "当前工程中找不到指定的章节。")
        require_script_timeline(project_timelines(connection, project_id, project_type), draft["timeline_id"])
        _validate_scene_layouts(connection, (draft["scene_layout_id"],))
        previous = connection.execute("""
            SELECT i.chapter_id, i.position, i.end_ticks FROM script_items AS i JOIN chapters AS c USING (chapter_id)
            WHERE c.script_id=? AND c.position<=? ORDER BY c.position DESC, i.position DESC LIMIT 1
        """, (chapter["script_id"], chapter["position"])).fetchone()
        position = previous["position"] + 1 if previous and previous["chapter_id"] == chapter_id else 1
        start = previous["end_ticks"] if previous else "0"
        item_id = uuid4().hex
        connection.execute("""
            INSERT INTO script_items (script_item_id, chapter_id, position, text, type, start_seconds, end_seconds,
                start_ticks, end_ticks, audio_element_ids_json, other_element_ids_json, scene_layout_id, timeline_id)
            VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?, '[]', '[]', ?, ?)
        """, (item_id, chapter_id, position, draft["text"], draft["type"], start, start,
              draft["scene_layout_id"], draft["timeline_id"]))
        _retime_following_items(connection, {"script_id": chapter["script_id"], "script_item_id": item_id,
                                            "chapter_position": chapter["position"], "position": position,
                                            "start_ticks": start}, duration_ticks)
        return {**read_scripts(connection, project_id, chapter["script_id"], project_type=project_type)[0],
                "script_item_id": item_id}


def patch_script_item(project_id: str, script_item_id: str, changes: dict, duration_ticks: int | None, *,
                      project_type: ProjectType = "pr", require_current: bool = True) -> dict:
    with write_connection(f"scripts:{project_type}:{project_id}") as connection:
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
        if text is not None or item_type is not None:
            connection.execute("""
                UPDATE script_items SET text=COALESCE(?, text), type=COALESCE(?, type) WHERE script_item_id=?
            """, (text, item_type, script_item_id))
        if "timeline_id" in changes:
            timeline_id = changes["timeline_id"]
            require_script_timeline(project_timelines(connection, project_id, project_type), timeline_id)
            connection.execute("UPDATE script_items SET timeline_id=? WHERE script_item_id=?", (timeline_id, script_item_id))
        if "scene_layout_id" in changes:
            scene_layout_id = changes["scene_layout_id"]
            _validate_scene_layouts(connection, (scene_layout_id,))
            connection.execute("UPDATE script_items SET scene_layout_id=? WHERE script_item_id=?", (scene_layout_id, script_item_id))
        if duration_ticks is not None and duration_ticks != int(item["end_ticks"]) - int(item["start_ticks"]):
            _retime_following_items(connection, item, duration_ticks)
        return {**read_scripts(connection, project_id, item["script_id"], project_type=project_type)[0], "script_item_id": script_item_id}


def delete_script(project_id: str, script_id: str, *, project_type: ProjectType = "pr") -> bool:
    with write_connection(f"scripts:{project_type}:{project_id}") as connection:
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
    """工程同步时保留旧脚本手动记录过的计划素材。"""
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
