import json
import sqlite3
from hashlib import sha256
from typing import Literal
from uuid import uuid4

from exceptions import PremiereError
from model.layout import SaveSceneLayoutArgs
from model.workspace import ProjectType
from utils.layout_geometry import polygon_center

from ..connection import read_connection, write_connection
from .scripts import _read_scene_layouts
from .workspaces import require_current_project


def get_item_owner(item_id: str) -> tuple[ProjectType, str]:
    with read_connection() as connection:
        owner = connection.execute("""
            SELECT s.project_type, s.project_id FROM script_items i
            JOIN chapters c USING (chapter_id) JOIN scripts s USING (script_id)
            WHERE i.script_item_id=?
        """, (item_id,)).fetchone()
    if owner is None:
        raise PremiereError("script_item_not_found", 404, "找不到该脚本条目。")
    return owner["project_type"], owner["project_id"]


def _item_layout(connection: sqlite3.Connection, host: ProjectType, project_id: str, item_id: str) -> dict:
    item = connection.execute("""
        SELECT i.scene_layout_id FROM script_items i JOIN chapters c USING (chapter_id)
        JOIN scripts s USING (script_id)
        WHERE s.project_type=? AND s.project_id=? AND i.script_item_id=?
    """, (host, project_id, item_id)).fetchone()
    if item is None:
        raise PremiereError("script_item_not_found", 404, "找不到该脚本条目。")
    scene_id = item["scene_layout_id"]
    scene = _read_scene_layouts(connection, {scene_id}).get(scene_id) if scene_id is not None else None
    revision_data = None if scene is None else {**scene, "layouts": [
        {key: value for key, value in region.items() if key not in {"center_x", "center_y"}} for region in scene["layouts"]
    ]}
    revision = sha256(json.dumps(revision_data, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
    undo, redo = connection.execute("""
        SELECT EXISTS(SELECT 1 FROM layout_history WHERE scene_layout_id=? AND is_redo=0),
               EXISTS(SELECT 1 FROM layout_history WHERE scene_layout_id=? AND is_redo=1)
    """, (scene_id, scene_id)).fetchone()
    return {"scene_layout": scene, "revision": revision, "can_undo": bool(undo), "can_redo": bool(redo)}


def get_item_layout(host: ProjectType, project_id: str, item_id: str) -> dict:
    with read_connection() as connection:
        return _item_layout(connection, host, project_id, item_id)


def _snapshot(scene: dict) -> dict:
    return {
        "project_id": scene["project_id"], "comp_id": scene["comp_id"], "sequence_id": scene["sequence_id"],
        "layouts": [{key: region[key] for key in ("layout_id", "layer_order", "name", "vertices")}
                    for region in scene["layouts"]],
    }


def _write_snapshot(connection: sqlite3.Connection, scene_id: str, snapshot: dict) -> None:
    project, comp, sequence = snapshot["project_id"], snapshot["comp_id"], snapshot["sequence_id"]
    if comp is not None:
        canvas = connection.execute("SELECT width, height FROM composition WHERE project_id=? AND comp_id=?",
                                    (project, comp)).fetchone()
    else:
        canvas = connection.execute("SELECT width, height FROM sequence WHERE project_id=? AND sequence_id=?",
                                    (project, sequence)).fetchone()
    if canvas is None or not canvas["width"] or not canvas["height"]:
        raise PremiereError("scene_canvas_unavailable", 422, "所选画布没有可用的尺寸。")

    rows = [
        (region["layout_id"], scene_id, region["layer_order"], region["name"],
         json.dumps(region["vertices"]), *polygon_center(region["vertices"]))
        for region in snapshot["layouts"]
    ]
    connection.execute("""
        INSERT INTO scene_layout (scene_layout_id, project_id, comp_id, sequence_id) VALUES (?, ?, ?, ?)
        ON CONFLICT (scene_layout_id) DO UPDATE SET project_id=excluded.project_id,
            comp_id=excluded.comp_id, sequence_id=excluded.sequence_id
    """, (scene_id, project, comp, sequence))
    connection.execute("DELETE FROM layout WHERE scene_layout_id=?", (scene_id,))
    connection.executemany("""
        INSERT INTO layout (layout_id, scene_layout_id, layer_order, name, vertices_json, center_x, center_y)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, rows)


def save_item_layout(host: ProjectType, project_id: str, item_id: str, args: SaveSceneLayoutArgs, *,
                     workspace_scoped: bool = False) -> dict:
    with write_connection() as connection:
        if workspace_scoped:
            require_current_project(connection, project_id, project_type=host)
        current = _item_layout(connection, host, project_id, item_id)
        if current["revision"] != args.revision:
            raise PremiereError("scene_layout_conflict", 409, "画面布局已更新，请重新加载后编辑。")
        scene = current["scene_layout"]
        scene_id = scene["scene_layout_id"] if scene else uuid4().hex
        existing = {region["layout_id"] for region in scene["layouts"]} if scene else set()
        used = set()
        layouts = []
        for layer_order, region in enumerate(args.layouts, start=1):
            layout_id = region.layout_id
            if layout_id is not None and layout_id not in existing:
                raise PremiereError("scene_region_not_found", 422, "该区域不属于当前画面布局。")
            if layout_id is None or layout_id in used:
                layout_id = uuid4().hex
            used.add(layout_id)
            layouts.append({"layout_id": layout_id, "layer_order": layer_order, "name": region.name,
                            "vertices": [list(point) for point in region.vertices]})

        snapshot = {"project_id": args.canvas_project_id, "comp_id": args.comp_id,
                    "sequence_id": args.sequence_id, "layouts": layouts}
        previous = _snapshot(scene) if scene else {**snapshot, "layouts": []}
        if scene and previous == snapshot:
            return current
        connection.resources.add(f"layout:{scene_id}")
        if scene is None:
            connection.resources.add(f"scripts:{host}:{project_id}")
        _write_snapshot(connection, scene_id, snapshot)
        if previous != snapshot:
            connection.execute("DELETE FROM layout_history WHERE scene_layout_id=? AND is_redo=1", (scene_id,))
            connection.execute("""
                INSERT INTO layout_history (scene_layout_id, step, is_redo, snapshot_json)
                SELECT ?, COALESCE(MAX(step), 0) + 1, 0, ? FROM layout_history
                WHERE scene_layout_id=? AND is_redo=0
            """, (scene_id, json.dumps(previous, ensure_ascii=False), scene_id))
        connection.execute("UPDATE script_items SET scene_layout_id=? WHERE script_item_id=?", (scene_id, item_id))
        return _item_layout(connection, host, project_id, item_id)


def restore_item_layout(host: ProjectType, project_id: str, item_id: str, revision: str,
                        action: Literal["undo", "redo"]) -> dict:
    with write_connection() as connection:
        current = _item_layout(connection, host, project_id, item_id)
        if current["revision"] != revision:
            raise PremiereError("scene_layout_conflict", 409, "画面布局已更新，请重新加载后编辑。")
        scene = current["scene_layout"]
        if not scene or not current[f"can_{action}"]:
            raise PremiereError("layout_history_empty", 422, "没有可恢复的布局记录。")
        scene_id = scene["scene_layout_id"]
        redo = action == "redo"
        order = "ASC" if redo else "DESC"
        entry = connection.execute(f"""
            SELECT step, snapshot_json FROM layout_history
            WHERE scene_layout_id=? AND is_redo=? ORDER BY step {order} LIMIT 1
        """, (scene_id, redo)).fetchone()
        connection.resources.add(f"layout:{scene_id}")
        _write_snapshot(connection, scene_id, json.loads(entry["snapshot_json"]))
        connection.execute("""
            UPDATE layout_history SET is_redo=?, snapshot_json=?
            WHERE scene_layout_id=? AND is_redo=? AND step=?
        """, (not redo, json.dumps(_snapshot(scene), ensure_ascii=False), scene_id, redo, entry["step"]))
        return _item_layout(connection, host, project_id, item_id)
