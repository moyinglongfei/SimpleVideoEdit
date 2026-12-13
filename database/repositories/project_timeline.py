import json
import sqlite3
from os.path import normcase
from pathlib import Path
from uuid import uuid4

from exceptions import PremiereError
from utils.file_names import asset_type

from ..connection import read_connection, write_connection
from ..models import utc_timestamp
from .scripts import script_element_ids
from .workspaces import require_current_project


_SEQUENCE_WRITE = """
    INSERT INTO project_sequences (project_id, sequence_id, name, width, height, timebase, settings_json)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT (project_id, sequence_id) DO UPDATE SET
        name=excluded.name, width=excluded.width, height=excluded.height,
        timebase=excluded.timebase, settings_json=excluded.settings_json
"""
_ELEMENT_WRITE = """
    INSERT INTO project_elements (
        element_id, path, path_key, pr_project_bins_json, kind, source_size_bytes, source_width, source_height, created_at
    ) VALUES (
        :element_id, :path, :path_key, :pr_project_bins_json, :kind, :source_size_bytes, :source_width, :source_height, :created_at
    ) ON CONFLICT (element_id) DO UPDATE SET
        path=excluded.path, path_key=excluded.path_key, pr_project_bins_json=excluded.pr_project_bins_json, kind=excluded.kind,
        source_size_bytes=excluded.source_size_bytes, source_width=excluded.source_width, source_height=excluded.source_height
"""
_CLIP_WRITE = """
    INSERT INTO project_clips (
        project_id, sequence_id, clip_id, element_id, name, track_type, track_number,
        start_seconds, end_seconds, start_ticks, end_ticks, source_in_seconds, source_out_seconds,
        source_in_ticks, source_out_ticks, opacity_percent, properties_json,
        effect_ids_json, transition_effect_ids_json, edited_at, edit_version
    ) VALUES (
        :project_id, :sequence_id, :clip_id, :element_id, :name, :track_type, :track_number,
        :start_seconds, :end_seconds, :start_ticks, :end_ticks, :source_in_seconds, :source_out_seconds,
        :source_in_ticks, :source_out_ticks, :opacity_percent, :properties_json,
        :effect_ids_json, :transition_effect_ids_json, :edited_at, :edit_version
    ) ON CONFLICT (project_id, sequence_id, clip_id) DO UPDATE SET
        element_id=excluded.element_id, name=excluded.name,
        track_type=excluded.track_type, track_number=excluded.track_number,
        start_seconds=excluded.start_seconds, end_seconds=excluded.end_seconds,
        start_ticks=excluded.start_ticks, end_ticks=excluded.end_ticks,
        source_in_seconds=excluded.source_in_seconds, source_out_seconds=excluded.source_out_seconds,
        source_in_ticks=excluded.source_in_ticks, source_out_ticks=excluded.source_out_ticks,
        opacity_percent=excluded.opacity_percent, properties_json=excluded.properties_json,
        effect_ids_json=excluded.effect_ids_json, transition_effect_ids_json=excluded.transition_effect_ids_json,
        edited_at=excluded.edited_at, edit_version=excluded.edit_version
"""
_CLIP_TIMING = (
    "start_seconds", "end_seconds", "start_ticks", "end_ticks",
    "source_in_seconds", "source_out_seconds", "source_in_ticks", "source_out_ticks",
)



def _new_element(element_id: str, path: str | None, kind: str, now: str) -> dict:
    return {
        "element_id": element_id, "path": path, "path_key": normcase(path) if path else None,
        "pr_project_bins_json": "{}", "kind": kind, "source_size_bytes": None,
        "source_width": None, "source_height": None, "created_at": now,
    }


def _file_size(path: str) -> int | None:
    try:
        return Path(path).stat().st_size
    except OSError:
        return None


def _effect_ids(properties: dict) -> list:
    components = properties.pop("components", None)
    values = properties.pop("effect_ids", None)
    if isinstance(values, dict):
        return [value for _, value in sorted(values.items(), key=lambda item: int(item[0]))]
    if values is not None:
        return values
    if isinstance(components, dict):
        components = [value for _, value in sorted(components.items(), key=lambda item: int(item[0]))]
    return [component.get("match_name") or component.get("name") for component in components or []]


def compact_sequence_effects(sequence: dict) -> dict[str, list[str]]:
    """保留效果标识，并将同一个转场实例关联给它的两侧片段。"""
    transitions_by_clip: dict[str, list[str]] = {}
    for key, transition in sorted(sequence.get("transitions", {}).items()):
        effect_id = transition.get("match_name") or transition["name"]
        reference = f"{effect_id}_{transition.get('transition_id') or key}"
        transition["effect_ref"] = reference
        for clip_id in dict.fromkeys((transition.get("left_clip_id"), transition.get("right_clip_id"))):
            if clip_id is not None:
                transitions_by_clip.setdefault(clip_id, []).append(reference)
    for element in sequence.get("elements", {}).values():
        for clip_id, part in element["segments"].items():
            if clip_id == element["element_id"]:
                properties = element["properties"]
            else:
                properties = part.setdefault("properties", {})
            properties["effect_ids"] = _effect_ids(properties)
            properties["transition_effect_ids"] = transitions_by_clip.get(clip_id, [])
    return transitions_by_clip


def _sequence_rows(project_id: str, sequences: dict):
    for sequence_id, data in sequences.items():
        yield (project_id, sequence_id, data.get("name"), data.get("width"), data.get("height"),
               data.get("timebase"), json.dumps(data.get("settings", {}), sort_keys=True))


def _clip_rows(project_id: str, element_id: str, element: dict) -> list[dict]:
    """从实时快照取出独立片段，保留画面和音频各自的属性。"""
    rows = []
    for clip_id, part in element["segments"].items():
        properties = dict(part.get("properties", element["properties"] if clip_id == element["element_id"] else {}))
        effect_ids = _effect_ids(properties)
        transition_effect_ids = properties.pop("transition_effect_ids", [])
        rows.append({
            "project_id": project_id, "sequence_id": element["sequence_id"], "element_id": element_id,
            "clip_id": clip_id, "name": part.get("name", element["name"]),
            "track_type": part["track_type"], "track_number": part["track_number"],
            **{field: part.get(field) for field in _CLIP_TIMING},
            "opacity_percent": properties.get("opacity_percent"),
            "properties_json": json.dumps(properties, ensure_ascii=False, sort_keys=True),
            "effect_ids_json": json.dumps(effect_ids, ensure_ascii=False),
            "transition_effect_ids_json": json.dumps(transition_effect_ids, ensure_ascii=False),
        })
    return rows


def _element_row(connection: sqlite3.Connection, path: Path | None, element_id: str | None) -> sqlite3.Row | None:
    if element_id is not None:
        return connection.execute("SELECT * FROM project_elements WHERE element_id=?", (element_id,)).fetchone()
    return connection.execute("SELECT * FROM project_elements WHERE path_key=?", (normcase(str(path)),)).fetchone()


def _analysis_fields(row: sqlite3.Row) -> dict:
    return {
        "analyze": json.loads(row["analyze"]) if row["analyze"] is not None else None,
        "analysis_data": json.loads(row["analysis_data_json"]) if row["analysis_data_json"] is not None else None,
    }


def _element_details(row: sqlite3.Row) -> dict:
    element = dict(row)
    element.pop("registered_project_ids_json")
    element.pop("analysis_data_json")
    element.update(_analysis_fields(row))
    assignments = json.loads(element.pop("pr_project_bins_json"))
    ae_projects = json.loads(element["ae_projects"])
    pr_ids = list(assignments)
    return {**element, "project_ids": pr_ids, "pr_project_ids": pr_ids,
            "ae_projects": ae_projects, "ae_project_ids": list(ae_projects), "bin_ids_by_project": assignments}


def find_analysis_element(*, path: Path | None, element_id: str | None) -> dict | None:
    """按素材 ID 或规范化路径读取已有分析。"""
    with read_connection() as connection:
        row = _element_row(connection, path, element_id)
    if row is None:
        return None
    return {
        "element_id": row["element_id"], "path": row["path"], "project_ids": list(json.loads(row["pr_project_bins_json"])),
        **_analysis_fields(row),
    }


def _ensure_element(connection: sqlite3.Connection, path: Path | None, element_id: str | None) -> sqlite3.Row:
    row = _element_row(connection, path, element_id)
    if row is not None:
        return row
    if element_id is not None or path is None:
        raise PremiereError("element_not_found", 404, "找不到指定的素材元素。")
    material = _new_element(uuid4().hex, str(path), asset_type(path), utc_timestamp())
    material["source_size_bytes"] = _file_size(str(path))
    connection.execute(_ELEMENT_WRITE, material)
    return connection.execute("SELECT * FROM project_elements WHERE element_id=?", (material["element_id"],)).fetchone()


def _element_assignments(row: sqlite3.Row, project_id: str, *, pin: bool = False) -> tuple[str, str]:
    assignments = json.loads(row["pr_project_bins_json"])
    registered = json.loads(row["registered_project_ids_json"])
    if (pin or project_id not in assignments) and project_id not in registered:
        registered.append(project_id)
    assignments.setdefault(project_id, [])
    return json.dumps(assignments, sort_keys=True), json.dumps(registered)


def has_audio_analysis(data: dict | None) -> bool:
    return isinstance(data, dict) and isinstance(data.get("bpm"), (int, float)) and isinstance(data.get("beat_times_seconds"), list)


def save_audio_analysis(
    project_id: str, *, path: Path | None, element_id: str | None, analyze: str, analysis_data: dict, force: bool,
) -> dict:
    """登记素材并存入音频测量数据。"""
    with write_connection() as connection:
        require_current_project(connection, project_id)
        row = _ensure_element(connection, path, element_id)
        assignments, registered = _element_assignments(row, project_id)
        result = _analysis_fields(row)
        cached = has_audio_analysis(result["analysis_data"]) and not force
        if not cached:
            result["analyze"] = analyze if force or result["analyze"] is None else result["analyze"]
            result["analysis_data"] = analysis_data
        connection.execute(
            """UPDATE project_elements SET analyze=?, analysis_data_json=?, pr_project_bins_json=?,
               registered_project_ids_json=? WHERE element_id=?""",
            (json.dumps(result["analyze"], ensure_ascii=False),
             json.dumps(result["analysis_data"], allow_nan=False), assignments, registered, row["element_id"]),
        )
        return {"element_id": row["element_id"], **result, "cached": cached}


def save_registered_element(project_id: str, *, path: Path | None, element_id: str | None, data: dict) -> dict:
    with write_connection() as connection:
        require_current_project(connection, project_id)
        element = _ensure_element(connection, path, element_id)
        element_id = element["element_id"]
        kind = data.get("kind", element["kind"])
        if (kind == "audio") != (element["kind"] == "audio"):
            reference = connection.execute("""
                SELECT 1 FROM script_items AS i
                WHERE EXISTS (SELECT 1 FROM json_each(i.audio_element_ids_json) WHERE value=?)
                   OR EXISTS (SELECT 1 FROM json_each(i.other_element_ids_json) WHERE value=?)
                LIMIT 1
            """, (element_id, element_id)).fetchone()
            if reference is not None:
                raise PremiereError("element_kind_in_use", 409, "素材已被脚本引用。请先更新或移除该引用，再调整音频归类。")
        assignments, registered = _element_assignments(element, project_id, pin=True)
        connection.execute("""
            UPDATE project_elements SET kind=?, source=?, analyze=?, analysis_data_json=COALESCE(?, analysis_data_json),
                source_size_bytes=COALESCE(?, source_size_bytes), source_width=COALESCE(?, source_width),
                source_height=COALESCE(?, source_height), pr_project_bins_json=?, registered_project_ids_json=?
            WHERE element_id=?
        """, (kind, data["source"], json.dumps(data["analyze"], ensure_ascii=False), data.get("analysis_data_json"),
              data.get("source_size_bytes"), data.get("source_width"), data.get("source_height"), assignments, registered, element_id))
        row = _element_row(connection, None, element_id)
        return {"project_id": project_id, **_element_details(row)}


def sync_timeline(
    connection: sqlite3.Connection, project_id: str, snapshot: dict, version: int, now: str,
) -> None:
    """同步序列、素材及箱位、实际片段和片段版本。"""
    sequences = snapshot["sequences"]
    sequence_ids = {row[0] for row in connection.execute(
        "SELECT sequence_id FROM project_sequences WHERE project_id=?", (project_id,),
    )}
    connection.executemany(_SEQUENCE_WRITE, _sequence_rows(project_id, sequences))
    old_elements = {row["element_id"]: dict(row) for row in connection.execute("SELECT * FROM project_elements")}
    path_ids = {row["path_key"]: element_id for element_id, row in old_elements.items() if row["path_key"] is not None}
    old_clips = {(row["sequence_id"], row["clip_id"]): row for row in connection.execute(
        "SELECT * FROM project_clips WHERE project_id=?", (project_id,),
    )}
    bins = snapshot.get("bins", {})
    materials = {}
    assigned_bins: dict[str, set[str]] = {}
    clips_to_write = []

    def material_for(path: str | None, kind: str, internal_id: str | None = None) -> dict:
        key = normcase(path) if path else None
        element_id = path_ids.get(key) if key is not None else internal_id
        if element_id is None:
            element_id = uuid4().hex
            path_ids[key] = element_id
        if element_id not in materials:
            material = old_elements[element_id].copy() if element_id in old_elements else _new_element(element_id, path, kind, now)
            if path:
                material["path"] = path
                size = _file_size(path)
                if size is not None:
                    material["source_size_bytes"] = size
            materials[element_id] = material
            assigned_bins[element_id] = set()
        return materials[element_id]

    for item_id, item in snapshot.get("media_items", {}).items():
        path = item["source_path"]
        if item.get("kind") == "adjustment_layer":
            material = material_for(None, "adjustment_layer", f"{project_id}:item:{item_id}")
            material["kind"] = "adjustment_layer"
        else:
            material = material_for(path, asset_type(Path(path)))
        if item["bin_id"] in bins:
            assigned_bins[material["element_id"]].add(item["bin_id"])

    for sequence in sequences.values():
        for element in sequence["elements"].values():
            path = element.get("source_path")
            source_item = element.get("source_item_id")
            internal_id = element.get("native_element_id")
            if internal_id is None:
                internal_id = f"{project_id}:item:{source_item}" if source_item else f"{project_id}:source:{element['element_id']}"
            material = material_for(path, element["kind"], internal_id)
            if element["kind"] in ("subtitle", "adjustment_layer"):
                material["kind"] = element["kind"]
            for field in ("source_width", "source_height"):
                if element.get(field) is not None:
                    material[field] = element[field]
            for clip in _clip_rows(project_id, material["element_id"], element):
                key = (clip["sequence_id"], clip["clip_id"])
                old = old_clips.pop(key, None)
                if old is None or any(old[field] != value for field, value in clip.items()):
                    clips_to_write.append({**clip, "edited_at": now, "edit_version": version})

    for element_id, material in materials.items():
        assignments = json.loads(material["pr_project_bins_json"])
        assignments[project_id] = sorted(assigned_bins[element_id])
        material["pr_project_bins_json"] = json.dumps(assignments, sort_keys=True, ensure_ascii=False)

    connection.executemany(_ELEMENT_WRITE, (row for element_id, row in materials.items() if old_elements.get(element_id) != row))
    connection.executemany(_CLIP_WRITE, clips_to_write)
    connection.executemany("DELETE FROM project_clips WHERE project_id=? AND sequence_id=? AND clip_id=?",
                           ((project_id, *key) for key in old_clips))
    connection.executemany("DELETE FROM project_sequences WHERE project_id=? AND sequence_id=?",
                           ((project_id, sequence_id) for sequence_id in sequence_ids - sequences.keys()))
    detached_ids = old_elements.keys() - materials.keys()
    script_elements = script_element_ids(connection, project_id) if detached_ids else set()
    for element_id in detached_ids:
        material = old_elements[element_id]
        assignments = json.loads(material["pr_project_bins_json"])
        if project_id not in assignments:
            continue
        if element_id in script_elements or project_id in json.loads(material["registered_project_ids_json"]):
            if not assignments[project_id]:
                continue
            assignments[project_id] = []
        else:
            del assignments[project_id]
        if assignments or json.loads(material["ae_projects"]):
            connection.execute("UPDATE project_elements SET pr_project_bins_json=? WHERE element_id=?",
                               (json.dumps(assignments, sort_keys=True, ensure_ascii=False), element_id))
        else:
            connection.execute("DELETE FROM project_elements WHERE element_id=?", (element_id,))

    connection.execute("DELETE FROM project_bins WHERE project_id=?", (project_id,))
    connection.executemany(
        "INSERT INTO project_bins (project_id, bin_id, parent_bin_id, name) VALUES (?, ?, ?, ?)",
        ((project_id, bin_id, row["parent_bin_id"], row["name"]) for bin_id, row in bins.items()),
    )


def read_timeline(connection: sqlite3.Connection, project_id: str) -> dict[str, list[dict]]:
    """读取工程中的元素、片段和素材箱。"""
    clip_ids: dict[str, list[str]] = {}
    clips = []
    for row in connection.execute("""
        SELECT c.*, e.path AS source_path FROM project_clips AS c JOIN project_elements AS e USING (element_id)
        WHERE c.project_id=? ORDER BY c.sequence_id, c.start_seconds, c.track_type, c.track_number, c.clip_id
    """, (project_id,)):
        clip = dict(row)
        clip["properties"] = json.loads(clip.pop("properties_json"))
        clip["effect_ids"] = json.loads(clip.pop("effect_ids_json"))
        clip["transition_effect_ids"] = json.loads(clip.pop("transition_effect_ids_json"))
        clip_ids.setdefault(clip["element_id"], []).append(clip["clip_id"])
        clips.append(clip)
    elements = []
    for row in connection.execute("""
        SELECT e.* FROM project_elements AS e
        WHERE EXISTS (SELECT 1 FROM json_each(e.pr_project_bins_json) AS p WHERE p.key=?)
        ORDER BY e.path, e.element_id
    """, (project_id,)):
        element = _element_details(row)
        element["clip_ids"] = clip_ids.get(element["element_id"], [])
        elements.append(element)
    bins = [dict(row) for row in connection.execute(
        "SELECT bin_id, parent_bin_id, name FROM project_bins WHERE project_id=? ORDER BY name, bin_id", (project_id,),
    )]
    return {"elements": elements, "clips": clips, "bins": bins}
