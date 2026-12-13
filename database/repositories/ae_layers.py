import json
import sqlite3
from os.path import normcase

from ..connection import read_connection


_PROPERTIES = (
    "enabled", "locked", "solo", "shy", "has_video", "has_audio", "audio_enabled", "three_d_layer",
    "time_remap_enabled", "blending_mode", "width", "height", "label", "comment", "parent_layer_index",
    "transform", "text", "text_style", "animation",
)
_VALUES = (
    "layer_index", "element_id", "parent_layer_id", "name", "kind", "in_point_seconds", "out_point_seconds",
    "start_time_seconds", "stretch_percent", "opacity_percent", "source_json", "properties_json", "effects_json",
)
_COLUMNS = ("project_id", "comp_id", "layer_id", *_VALUES, "edited_at", "edit_version")
_WRITE_LAYER = f"""
    INSERT INTO ae_layer ({', '.join(_COLUMNS)})
    VALUES ({', '.join(f':{column}' for column in _COLUMNS)})
    ON CONFLICT (project_id, comp_id, layer_id) DO UPDATE SET
        {', '.join(f'{column}=excluded.{column}' for column in (*_VALUES, 'edited_at', 'edit_version'))}
"""


def layer_element_key(layer: dict) -> tuple[str, str | int] | None:
    source = layer.get("source") or {}
    if source.get("path"):
        return "path", normcase(source["path"])
    if layer["kind"] == "precomposition":
        return "composition", source["comp_id"]
    if layer["kind"] == "solid":
        return "item", source["item_id"]
    if layer["kind"] in {"text", "shape", "null", "adjustment_layer", "camera", "light"} and layer["layer_id"] is not None:
        return "layer", layer["layer_id"]
    return None


def sync_layers(
    connection: sqlite3.Connection, project_id: str, snapshot: dict,
    element_ids: dict[tuple[str, str | int], str], now: str, edit_version: int,
) -> None:
    """同步实际图层，仅为发生变化的行更新编辑版本和时间。"""
    previous = {(row["comp_id"], row["layer_id"]): row for row in connection.execute(
        "SELECT * FROM ae_layer WHERE project_id=?", (project_id,),
    )}
    writes = []
    for comp in snapshot["compositions"]:
        for layer in comp.get("layers", []):
            layer_id = layer["layer_id"]
            if layer_id is None:
                continue
            comp_id = comp["comp_id"]
            source = layer.get("source")
            key = layer_element_key(layer)
            values = {
                "project_id": project_id, "comp_id": comp_id, "layer_id": layer_id, "layer_index": layer["index"],
                **{name: layer[name] for name in ("parent_layer_id", "name", "kind", "in_point_seconds",
                                                "out_point_seconds", "start_time_seconds", "stretch_percent")},
                "element_id": element_ids.get(key) if key is not None else None,
                "opacity_percent": layer.get("transform", {}).get("opacity_percent", {}).get("value"),
                "source_json": json.dumps(source, sort_keys=True) if source is not None else None,
                "properties_json": json.dumps({key: layer[key] for key in _PROPERTIES if key in layer}, sort_keys=True),
                "effects_json": json.dumps(layer.get("effects", []), sort_keys=True),
            }
            old = previous.pop((comp_id, layer_id), None)
            if old is None or any(old[column] != values[column] for column in _VALUES):
                writes.append({**values, "edited_at": now, "edit_version": edit_version})
    connection.executemany(_WRITE_LAYER, writes)
    connection.executemany("DELETE FROM ae_layer WHERE project_id=? AND comp_id=? AND layer_id=?",
                           ((project_id, *key) for key in previous))


def read_layers(connection: sqlite3.Connection, project_id: str, comp_id: int | None = None) -> list[dict]:
    results = []
    for row in connection.execute("""
        SELECT * FROM ae_layer WHERE project_id=? AND (? IS NULL OR comp_id=?) ORDER BY comp_id, layer_index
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
        results.append(item)
    return results


def get_composition_layers(project_id: str, comp_id: int) -> tuple[int, list[dict]] | None:
    with read_connection() as connection:
        project = connection.execute("""
            SELECT p.edit_version FROM ae_project AS p JOIN ae_composition AS c USING (project_id)
            WHERE p.project_id=? AND c.comp_id=?
        """, (project_id, comp_id)).fetchone()
        if project is None:
            return None
        return project["edit_version"], read_layers(connection, project_id, comp_id)
