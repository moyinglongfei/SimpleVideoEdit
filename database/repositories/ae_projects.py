import json
import sqlite3
from collections import defaultdict
from os.path import normcase
from pathlib import Path
from uuid import uuid4

from ..connection import read_connection, write_connection
from ..models import utc_timestamp
from .layers import read_layers, sync_layers
from .project_catalog import _file_times
from .pr_project_revisions import _diff
from .project_timeline import _element_details, _ensure_element
from .scripts import read_scripts, script_element_ids


def _project_details(connection: sqlite3.Connection, row: sqlite3.Row) -> dict:
    snapshot = json.loads(row["snapshot_json"])
    snapshot.pop("_scanned_comp_ids", None)
    folders = [dict(folder) for folder in connection.execute("""
        SELECT folder_id, parent_folder_id, name FROM folder WHERE project_id=? ORDER BY folder_id
    """, (row["project_id"],))]
    compositions = [dict(comp) for comp in connection.execute("""
        SELECT comp_id, name, width, height, pixel_aspect, duration_seconds, frame_rate, layer_count,
               display_start_seconds, drop_frame, parent_comp_ids
        FROM composition WHERE project_id=? ORDER BY rowid
    """, (row["project_id"],))]
    for comp in compositions:
        comp["drop_frame"] = bool(comp["drop_frame"])
        parents = comp["parent_comp_ids"]
        comp["parent_comp_ids"] = json.loads(parents) if parents is not None else None
    elements = [
        _element_details(element)
        for element in connection.execute("""
            SELECT e.* FROM element AS e
            WHERE e.path IS NOT NULL AND EXISTS (SELECT 1 FROM json_each(e.ae_projects) WHERE key=?)
            ORDER BY e.path, e.element_id
        """, (row["project_id"],))
    ]
    layers_by_comp = defaultdict(list)
    for layer in read_layers(connection, row["project_id"]):
        layers_by_comp[layer["comp_id"]].append(layer)
    previous_comps = {comp["comp_id"]: comp for comp in snapshot.get("compositions", [])}
    for composition in compositions:
        comp_id = composition["comp_id"]
        recorded = previous_comps.get(comp_id, {}).get("layers", [])
        composition["layers"] = layers_by_comp.get(comp_id, recorded)
    scripts = read_scripts(connection, row["project_id"], project_type="ae")
    script_id = row["script_id"]
    return {
        **snapshot, "project_id": row["project_id"],
        "created_at": row["created_at"], "edited_at": row["edited_at"], "saved_at": row["saved_at"],
        "edit_version": row["edit_version"],
        "script_id": script_id, "script": next((script for script in scripts if script["script_id"] == script_id), None),
        "scripts": scripts,
        "elements": elements, "folders": folders, "compositions": compositions or snapshot.get("compositions", []),
    }


def _sync_element_links(
    connection: sqlite3.Connection, project_id: str, media_folder_ids: dict[str, list[int]],
) -> dict[str, str]:
    assignments = {row["element_id"]: row for row in connection.execute("""
        SELECT element_id, path, ae_projects FROM element AS e
        WHERE EXISTS (SELECT 1 FROM json_each(e.ae_projects) WHERE key=?)
    """, (project_id,))}
    current = {}
    element_ids = {}
    for source, folder_ids in media_folder_ids.items():
        row = _ensure_element(connection, Path(source), None)
        element_id = row["element_id"]
        element_ids[row["path_key"]] = element_id
        current[element_id] = folder_ids
        assignments.setdefault(element_id, row)

    referenced = script_element_ids(connection, project_id, project_type="ae")
    updates = []
    for element_id, row in assignments.items():
        projects = json.loads(row["ae_projects"])
        folder_ids = current.get(element_id)
        if folder_ids is None and row["path"] is not None and element_id in referenced:
            folder_ids = []
        if folder_ids == projects.get(project_id):
            continue
        if folder_ids is None:
            del projects[project_id]
        else:
            projects[project_id] = folder_ids
        updates.append((json.dumps(projects, sort_keys=True), element_id))
    connection.executemany("UPDATE element SET ae_projects=? WHERE element_id=?", updates)
    return element_ids


def _version_content(snapshot: dict, detailed_ids: set[int] | None = None) -> dict:
    return {
        "bits_per_channel": snapshot.get("bits_per_channel"),
        "media_folder_ids": snapshot.get("media_folder_ids", {}),
        "folders": {str(folder["folder_id"]): folder for folder in snapshot.get("folders", [])},
        "compositions": {
            str(comp["comp_id"]): {
                **{key: value for key, value in comp.items() if key != "layers"},
                **({"layers": {str(layer["layer_id"] if layer["layer_id"] is not None else layer["index"]): layer
                               for layer in comp.get("layers", [])}}
                   if detailed_ids is None or comp["comp_id"] in detailed_ids else {}),
            }
            for comp in snapshot.get("compositions", [])
        },
    }


def save_project(path: Path, snapshot: dict, *, action: str | None = None) -> dict:
    """在同一事务中写入 AE 工程快照、文件夹和素材位置。"""
    path_key = normcase(str(path))
    created_at, saved_at = _file_times(path)
    now = utc_timestamp()
    with write_connection() as connection:
        prior = connection.execute("SELECT edit_version, snapshot_json, saved_at FROM ae_project WHERE path_key=?",
                                   (path_key,)).fetchone()
        fresh = snapshot
        previous = json.loads(prior["snapshot_json"]) if prior else {}
        old_comps = {comp["comp_id"]: comp for comp in previous.get("compositions", [])}
        incoming_ids = {comp["comp_id"] for comp in fresh["compositions"]}
        detailed_ids = {comp["comp_id"] for comp in fresh["compositions"] if "layers" in comp}
        scanned_ids = set(previous.get("_scanned_comp_ids", [])) if previous.get("revision") == fresh.get("revision") else set()
        snapshot = {**fresh, "compositions": [
            comp if "layers" in comp else {**comp, "layers": old_comps.get(comp["comp_id"], {}).get("layers", [])}
            for comp in fresh["compositions"]
        ]}
        snapshot["_scanned_comp_ids"] = sorted((scanned_ids | detailed_ids) & incoming_ids)
        raw = json.dumps(snapshot, ensure_ascii=True, sort_keys=True)
        compared_ids = detailed_ids | (old_comps.keys() - incoming_ids) | (incoming_ids - old_comps.keys())
        current = _version_content(snapshot, compared_ids)
        base_version = prior["edit_version"] if prior else 0
        before = _version_content(previous, compared_ids) if prior else ({} if action else current)
        changes = _diff(before, current)
        version = base_version + int(bool(changes) or action is not None)
        row = connection.execute("""
            INSERT INTO ae_project (project_id, name, path, path_key, created_at, edited_at, saved_at, snapshot_json, edit_version)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(path_key) DO UPDATE SET
                name=excluded.name, path=excluded.path,
                edited_at=CASE WHEN edit_version<>excluded.edit_version
                               THEN excluded.edited_at ELSE edited_at END,
                saved_at=COALESCE(excluded.saved_at, saved_at), snapshot_json=excluded.snapshot_json,
                edit_version=excluded.edit_version
            RETURNING *
        """, (uuid4().hex, path.stem, str(path), path_key, created_at or now, now, saved_at, raw, version)).fetchone()
        project_id = row["project_id"]
        if not prior or prior["snapshot_json"] != raw or prior["saved_at"] != row["saved_at"] or version != base_version:
            connection.resources.add(f"project:ae:{project_id}")
        if prior is not None and version == base_version:
            legacy_element = connection.execute("""
                SELECT 1 FROM element AS e WHERE e.path IS NULL
                AND EXISTS (SELECT 1 FROM json_each(e.ae_projects) WHERE key=?) LIMIT 1
            """, (project_id,)).fetchone()
            if legacy_element is None:
                return _project_details(connection, row)
            element_ids = _sync_element_links(connection, project_id, snapshot["media_folder_ids"])
            sync_layers(connection, project_id, fresh, element_ids, now, version)
            return _project_details(connection, row)
        if version != base_version:
            connection.execute("INSERT INTO ae_project_revisions VALUES (?, ?, ?, ?, ?, ?, ?)", (
                project_id, version, base_version, "agent" if action else "after_effects", action or "ae_change", now,
                json.dumps(changes, ensure_ascii=True),
            ))
        old_comps = {item[0] for item in connection.execute(
            "SELECT comp_id FROM composition WHERE project_id=?", (project_id,),
        )}
        connection.executemany("""
            INSERT INTO composition (project_id, comp_id, name, width, height, pixel_aspect, duration_seconds,
                                        frame_rate, layer_count, display_start_seconds, drop_frame, parent_comp_ids)
            VALUES (:project_id, :comp_id, :name, :width, :height, :pixel_aspect, :duration_seconds, :frame_rate,
                    :layer_count, :display_start_seconds, :drop_frame, :parent_comp_ids)
            ON CONFLICT (project_id, comp_id) DO UPDATE SET
                name=excluded.name, width=excluded.width, height=excluded.height, pixel_aspect=excluded.pixel_aspect,
                duration_seconds=excluded.duration_seconds, frame_rate=excluded.frame_rate, layer_count=excluded.layer_count,
                display_start_seconds=excluded.display_start_seconds, drop_frame=excluded.drop_frame,
                parent_comp_ids=excluded.parent_comp_ids
        """, (
            {**comp, "project_id": project_id,
             "parent_comp_ids": json.dumps(comp["parent_comp_ids"]) if comp.get("parent_comp_ids") else None}
            for comp in snapshot["compositions"]
        ))
        retained_comps = {comp["comp_id"] for comp in snapshot["compositions"]}
        connection.executemany("DELETE FROM composition WHERE project_id=? AND comp_id=?",
                               ((project_id, comp_id) for comp_id in old_comps - retained_comps))
        connection.execute("DELETE FROM folder WHERE project_id=?", (project_id,))
        connection.executemany("""
            INSERT INTO folder (project_id, folder_id, parent_folder_id, name)
            VALUES (:project_id, :folder_id, :parent_folder_id, :name)
        """, ({**folder, "project_id": project_id} for folder in snapshot["folders"]))
        element_ids = _sync_element_links(connection, project_id, snapshot["media_folder_ids"])
        sync_layers(connection, project_id, fresh, element_ids, now, version)
        return _project_details(connection, row)


def get_project(project_id: str) -> dict | None:
    """按 ID 读取已登记的 AE 工程及关联素材。"""
    with read_connection() as connection:
        row = connection.execute("SELECT * FROM ae_project WHERE project_id=?", (project_id,)).fetchone()
        return _project_details(connection, row) if row else None


def get_revision_snapshot(project_id: str, revision: int, active_comp_id: int | None, comp_ids: list[int] | None) -> dict | None:
    with read_connection() as connection:
        row = connection.execute("SELECT * FROM ae_project WHERE project_id=?", (project_id,)).fetchone()
        if row is None:
            return None
        snapshot = json.loads(row["snapshot_json"])
        required = comp_ids if comp_ids is not None else ([active_comp_id] if active_comp_id is not None else [])
        if (snapshot.get("revision") != revision or snapshot.get("active_comp_id") != active_comp_id
                or not set(required).issubset(snapshot.get("_scanned_comp_ids", []))):
            return None
        return _project_details(connection, row)


def get_project_path(project_id: str) -> str | None:
    with read_connection() as connection:
        row = connection.execute("SELECT path FROM ae_project WHERE project_id=?", (project_id,)).fetchone()
        return row["path"] if row else None


def changes_since(project_id: str, after_version: int) -> dict | None:
    with read_connection() as connection:
        project = connection.execute("SELECT edit_version FROM ae_project WHERE project_id=?", (project_id,)).fetchone()
        if project is None:
            return None
        changes = []
        for row in connection.execute("""
            SELECT edit_version, base_version, source, action, created_at, changes_json FROM ae_project_revisions
            WHERE project_id=? AND edit_version>? ORDER BY edit_version
        """, (project_id, after_version)):
            revision = dict(row)
            revision["changes"] = json.loads(revision.pop("changes_json"))
            changes.append(revision)
        return {"project_id": project_id, "current_version": project["edit_version"], "changes": changes}


def list_projects() -> list[dict]:
    """列出已登记的 AE 工程和元素数量。"""
    with read_connection() as connection:
        return [dict(row) for row in connection.execute("""
            SELECT project_id, name AS project_name, path AS project_path, created_at, edited_at, saved_at, edit_version,
                   (SELECT COUNT(*) FROM composition AS c WHERE c.project_id=p.project_id) AS composition_count,
                   (SELECT COUNT(*) FROM element AS e
                    WHERE e.path IS NOT NULL
                    AND EXISTS (SELECT 1 FROM json_each(e.ae_projects) WHERE key=p.project_id)) AS element_count
            FROM ae_project AS p ORDER BY edited_at DESC, name, path
        """)]


def remove_project(path: Path) -> str | None:
    """移除 AE 工程目录记录和该工程的素材关联。"""
    with write_connection() as connection:
        cleared = connection.execute("""
            UPDATE workspaces SET ae_comp_id=NULL, updated_at=?
            WHERE ae_project_id=(SELECT project_id FROM ae_project WHERE path_key=?)
        """, (utc_timestamp(), normcase(str(path))))
        if cleared.rowcount:
            connection.resources.add("workspace")
        row = connection.execute(
            "DELETE FROM ae_project WHERE path_key=? RETURNING project_id", (normcase(str(path)),),
        ).fetchone()
        if row is None:
            return None
        project_id = row["project_id"]
        connection.resources.add(f"project:ae:{project_id}")
        _sync_element_links(connection, project_id, {})
        return project_id
