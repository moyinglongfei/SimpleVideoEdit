import json
import sqlite3
from os.path import normcase

from ..connection import read_connection


_PROPERTIES = (
    "enabled", "locked", "solo", "shy", "has_video", "has_audio", "audio_enabled", "three_d_layer",
    "time_remap_enabled", "blending_mode", "width", "height", "label", "comment", "parent_layer_index",
    "transform", "text", "text_style", "animation", "masks", "shape_paths", "track_matte_layer_id", "track_matte_type",
)
_VALUES = (
    "layer_index", "element_id", "parent_layer_id", "name", "kind", "in_point_seconds", "out_point_seconds",
    "start_time_seconds", "stretch_percent", "opacity_percent", "source_json", "properties_json", "effects_json",
)
_COLUMNS = ("project_id", "comp_id", "layer_id", *_VALUES, "edited_at", "edit_version")
_WRITE_LAYER = f"""
    INSERT INTO layer ({', '.join(_COLUMNS)})
    VALUES ({', '.join(f':{column}' for column in _COLUMNS)})
    ON CONFLICT (project_id, comp_id, layer_id) DO UPDATE SET
        {', '.join(f'{column}=excluded.{column}' for column in (*_VALUES, 'edited_at', 'edit_version'))}
"""


def sync_layers(
    connection: sqlite3.Connection, project_id: str, snapshot: dict,
    element_ids_by_path: dict[str, str], now: str, edit_version: int,
) -> None:
    """同步实际图层，仅为发生变化的行更新编辑版本和时间。"""
    compositions = [comp for comp in snapshot["compositions"] if "layers" in comp]
    if not compositions:
        return
    comp_ids = json.dumps([comp["comp_id"] for comp in compositions])
    previous = {(row["comp_id"], row["layer_id"]): row for row in connection.execute(
        "SELECT * FROM layer WHERE project_id=? AND comp_id IN (SELECT value FROM json_each(?))", (project_id, comp_ids),
    )}
    writes = []
    for comp in compositions:
        for layer in comp.get("layers", []):
            layer_id = layer["layer_id"]
            if layer_id is None:
                continue
            comp_id = comp["comp_id"]
            source = layer.get("source")
            path = source.get("path") if source else None
            values = {
                "project_id": project_id, "comp_id": comp_id, "layer_id": layer_id, "layer_index": layer["index"],
                **{name: layer[name] for name in ("parent_layer_id", "name", "kind", "in_point_seconds",
                                                "out_point_seconds", "start_time_seconds", "stretch_percent")},
                "element_id": element_ids_by_path.get(normcase(path)) if path else None,
                "opacity_percent": layer.get("transform", {}).get("opacity_percent", {}).get("value"),
                "source_json": json.dumps(source, sort_keys=True) if source is not None else None,
                "properties_json": json.dumps({key: layer[key] for key in _PROPERTIES if key in layer}, sort_keys=True),
                "effects_json": json.dumps(layer.get("effects", []), sort_keys=True),
            }
            old = previous.pop((comp_id, layer_id), None)
            if old is None or any(old[column] != values[column] for column in _VALUES):
                writes.append({**values, "edited_at": now, "edit_version": edit_version})
    connection.executemany(_WRITE_LAYER, writes)
    connection.executemany("DELETE FROM layer WHERE project_id=? AND comp_id=? AND layer_id=?",
                           ((project_id, *key) for key in previous))
    _sync_relationships(connection, project_id, compositions, comp_ids)


def _sync_relationships(connection: sqlite3.Connection, project_id: str, compositions: list[dict], comp_ids: str) -> None:
    previous = {(row["comp_id"], row["layer_id"], row["relation_type"]): (row["target_layer_id"], row["matte_type"])
                for row in connection.execute("SELECT * FROM layer_relationship WHERE project_id=? AND comp_id IN (SELECT value FROM json_each(?))", (project_id, comp_ids))}
    current = {}
    for comp in compositions:
        layers = {layer["layer_id"]: layer for layer in comp.get("layers", []) if layer["layer_id"] is not None}
        for layer_id, layer in layers.items():
            parent = layer.get("parent_layer_id")
            if parent in layers and parent != layer_id:
                current[comp["comp_id"], layer_id, "parent"] = (parent, None)
            matte = layer.get("track_matte_layer_id")
            matte_type = layer.get("track_matte_type")
            if matte in layers and matte != layer_id and matte_type is not None:
                current[comp["comp_id"], layer_id, "track_matte"] = (matte, matte_type)
    connection.executemany("""
        INSERT INTO layer_relationship (project_id, comp_id, layer_id, relation_type, target_layer_id, matte_type)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (project_id, comp_id, layer_id, relation_type)
        DO UPDATE SET target_layer_id=excluded.target_layer_id, matte_type=excluded.matte_type
    """, ((project_id, *key, *value) for key, value in current.items() if value != previous.get(key)))
    connection.executemany("""
        DELETE FROM layer_relationship WHERE project_id=? AND comp_id=? AND layer_id=? AND relation_type=?
    """, ((project_id, *key) for key in previous.keys() - current.keys()))


def read_layers(connection: sqlite3.Connection, project_id: str, comp_id: int | None = None) -> list[dict]:
    results = []
    for row in connection.execute("""
        SELECT * FROM layer WHERE project_id=? AND (? IS NULL OR comp_id=?) ORDER BY comp_id, layer_index
    """, (project_id, comp_id, comp_id)):
        item = dict(row)
        item.pop("project_id")
        item["index"] = item.pop("layer_index")
        item.update(json.loads(item.pop("properties_json")))
        item["effects"] = json.loads(item.pop("effects_json"))
        raw_source = item.pop("source_json")
        item["source"] = json.loads(raw_source) if raw_source is not None else None
        if item["source"] and item["source"].get("path"):
            item["source"]["element_id"] = item["element_id"]
        else:
            item["element_id"] = None
        results.append(item)
    return results


def get_composition_layers(project_id: str, comp_id: int) -> tuple[int, list[dict]] | None:
    with read_connection() as connection:
        project = connection.execute("""
            SELECT p.edit_version FROM ae_project AS p JOIN composition AS c USING (project_id)
            WHERE p.project_id=? AND c.comp_id=?
        """, (project_id, comp_id)).fetchone()
        if project is None:
            return None
        return project["edit_version"], read_layers(connection, project_id, comp_id)
