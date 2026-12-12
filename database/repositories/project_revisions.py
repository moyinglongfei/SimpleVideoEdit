import json
import sqlite3
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from exceptions import PremiereError
from utils.file_names import file_type

from ..connection import database_exists, read_connection, table_exists, write_connection
from ..models import CREATE_REVISIONS
from .project_catalog import _file_times, _timestamp, initialize_catalog
from .project_timeline import compact_sequence_effects, initialize_timeline, sync_timeline
from .scripts import initialize_scripts
from .workspaces import require_current_project


def initialize_revisions(connection: sqlite3.Connection) -> None:
    """在数据库中建立编辑版本字段和版本历史表。"""
    if not table_exists(connection, "project_revisions"):
        initialize_catalog(connection)
        connection.execute("ALTER TABLE projects ADD COLUMN edit_version INTEGER NOT NULL DEFAULT 0")
        connection.execute("ALTER TABLE projects ADD COLUMN snapshot_json TEXT")
        connection.execute(CREATE_REVISIONS)
    initialize_timeline(connection)
    if not table_exists(connection, "script_items"):
        initialize_scripts(connection)


def _diff(before: Any, after: Any, path: tuple[str, ...] = ()) -> list[dict]:
    """逐字段比较两个快照，记录变化的路径和前后值。"""
    media_item = len(path) == 2 and path[0] == "media_items"
    if isinstance(before, dict) and isinstance(after, dict) and not media_item:
        changed = []
        for key in sorted(before.keys() | after.keys()):
            changed.extend(_diff(before.get(key), after.get(key), (*path, key)))
        return changed
    return [] if before == after else [{"path": list(path), "before": before, "after": after}]


def _normalize(snapshot: dict) -> Path:
    """统一快照中的文件路径及片段类型。"""
    project_path = Path(snapshot["project_path"]).resolve()
    snapshot["project_path"] = str(project_path)
    paths: dict[str, Path] = {}

    def normalized(raw: str) -> Path:
        if raw not in paths:
            paths[raw] = Path(raw).resolve()
        return paths[raw]

    for item in snapshot.get("media_items", {}).values():
        if item.get("source_path"):
            item["source_path"] = str(normalized(item["source_path"]))
    for sequence_id, sequence in snapshot["sequences"].items():
        compact_sequence_effects(sequence)
        for element in sequence["elements"].values():
            raw = element.get("source_path")
            source = normalized(raw) if raw else None
            element["source_path"] = str(source) if source else None
            if source is not None or not element.get("source_item_id"):
                element.pop("source_item_id", None)
            is_graphic = element.pop("is_graphic", False)
            is_adjustment = element.pop("is_adjustment_layer", False)
            if element.get("native_element_id"):
                kind = element["kind"]
            elif is_adjustment:
                kind = "adjustment_layer"
            elif element.pop("is_sequence", False):
                kind = "sequence"
            elif is_graphic:
                kind = "subtitle" if source and source.name.lower() == "premiere_text.aegraphic" else "graphic"
            elif element["track_type"] == "audio":
                kind = "audio"
            else:
                kind = file_type(source) if source else "other"
            element.update(sequence_id=sequence_id, kind=kind)
            if kind == "image":
                for part in element["segments"].values():
                    for key in ("source_in_seconds", "source_out_seconds", "source_in_ticks", "source_out_ticks"):
                        part[key] = None
    return project_path


def _merge_native_elements(snapshot: dict, previous: dict) -> None:
    """保留桥接读不到的字幕，并将打开后拿到的文字片段关联回素材。"""
    for sequence_id, sequence in snapshot["sequences"].items():
        old = previous["sequences"].get(sequence_id, {}).get("elements", {})
        elements = sequence["elements"]
        for key, native in old.items():
            if "native_element_id" not in native:
                continue
            if native["track_type"] == "caption":
                elements.setdefault(key, native)
                track_key = f"caption:{native['track_number']}"
                sequence.setdefault("tracks", {}).setdefault(track_key, {"name": f"字幕 {native['track_number']}"})
                continue
            live = elements.get(key) if not key.startswith("native:") else None
            if live is None:
                retained = native["segments"][key]
                for candidate in elements.values():
                    is_text = "AE.ADBE Text" in candidate["properties"].get("effect_ids", [])
                    if not is_text or candidate.get("native_element_id") or candidate["name"] != native["name"]:
                        continue
                    primary = candidate["segments"][candidate["element_id"]]
                    if all(primary[field] == retained[field] for field in ("start_ticks", "end_ticks", "track_number")):
                        live = candidate
                        break
            if live is not None:
                live.update(native_element_id=native["native_element_id"], kind=native["kind"], source_path=None)
                if "text" in native["properties"]:
                    live["properties"].setdefault("text", native["properties"]["text"])
                if "text_style" in native["properties"]:
                    live["properties"]["text_style"] = {
                        **native["properties"]["text_style"], **live["properties"].get("text_style", {}),
                    }


def record_native_placement(
    project_id: str, expected_version: int, action: str, placement: dict, metadata: dict,
    apply: Callable[[], None],
) -> int:
    """在工程文件提交时登记对应的素材、片段和版本。"""
    with write_connection() as connection:
        require_current_project(connection, project_id)
        row = connection.execute("SELECT * FROM projects WHERE project_id=?", (project_id,)).fetchone()
        if row is None:
            raise PremiereError("project_not_found", 404, "找不到该工程。")
        if row["edit_version"] != expected_version:
            raise PremiereError("version_conflict", 409, "工程版本已变化，请根据变更重新规划。",
                                details={"expected_version": expected_version, **(changes_since(project_id, expected_version) or {})})
        before = json.loads(row["snapshot_json"] or "{}") or {"project_id": project_id, "project_path": row["path"], "sequences": {}}
        snapshot = json.loads(row["snapshot_json"]) if row["snapshot_json"] else {**before, "sequences": {}}
        sequence_id = placement["sequence_id"]
        sequence = snapshot["sequences"].setdefault(sequence_id, {
            "name": placement["sequence_name"], "width": placement["width"], "height": placement["height"],
            "timebase": placement["timebase"], "elements": {},
        })
        clip_id = placement["clip_id"]
        track_type, track_number = placement["track_type"], placement["track_number"]
        sequence.setdefault("tracks", {}).setdefault(f"{track_type}:{track_number}", {"name": f"{track_type} {track_number}"})
        part = {field: placement[field] for field in (
            "start_ticks", "end_ticks", "start_seconds", "end_seconds", "track_type", "track_number",
        )}
        sequence["elements"][clip_id] = {
            "element_id": clip_id, "native_element_id": placement["element_id"], "sequence_id": sequence_id,
            "name": placement["name"], "kind": placement["kind"], "track_type": track_type, "track_number": track_number,
            "source_path": None,
            "properties": {field: placement[field] for field in ("text", "text_style") if field in placement},
            "segments": {clip_id: part},
        }
        version = expected_version + 1
        now = _timestamp(datetime.now(timezone.utc))
        changes = _diff(before, snapshot)
        sync_timeline(connection, project_id, snapshot, version, now)
        connection.execute("UPDATE project_elements SET source=?, analyze=?, analysis_data_json=? WHERE element_id=?",
                           (metadata["source"], json.dumps(metadata["analyze"], ensure_ascii=False),
                            metadata.get("analysis_data_json"), placement["element_id"]))
        connection.execute("UPDATE projects SET edit_version=?, snapshot_json=?, edited_at=?, saved_at=? WHERE project_id=?",
                           (version, json.dumps(snapshot, ensure_ascii=True), now, now, project_id))
        connection.execute("INSERT INTO project_revisions VALUES (?, ?, ?, 'agent', ?, ?, ?)",
                           (project_id, version, expected_version, action, now, json.dumps(changes, ensure_ascii=True)))
        apply()
        return version


def sync_project(
    snapshot: dict, *, action: str | None = None, saved: bool = False, record_unchanged: bool = True,
    element_metadata: list[dict] | None = None,
) -> int:
    """同一事务内同步工程、素材元素、实际片段和版本历史。"""
    project_path = _normalize(snapshot)
    project_id = snapshot["project_id"]
    with write_connection() as connection:
        initialize_revisions(connection)
        prior = connection.execute(
            "SELECT edit_version, snapshot_json FROM projects WHERE project_id = ?", (project_id,),
        ).fetchone()
        base_version, raw = prior or (0, None)
        previous = json.loads(raw) if raw is not None else None
        new_media_context = False
        if previous is not None:
            _merge_native_elements(snapshot, previous)
            for key in ("bins", "media_items"):
                if key in snapshot and key not in previous:
                    previous[key] = snapshot[key]
                    new_media_context = True
        changes = _diff(previous if previous is not None else ({} if action else snapshot), snapshot)
        if not changes and not record_unchanged:
            action = None
        if previous is not None and not changes and action is None and not new_media_context and not saved:
            return base_version
        version = base_version + int(bool(changes) or action is not None)
        now = _timestamp(datetime.now(timezone.utc))
        birth, modified = _file_times(project_path)
        connection.execute("""
            INSERT INTO projects (project_id, name, path, created_at, edited_at, saved_at, edit_version, snapshot_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET name = excluded.name, path = excluded.path,
                created_at = COALESCE(projects.created_at, excluded.created_at),
                edited_at = COALESCE(excluded.edited_at, projects.edited_at),
                saved_at = COALESCE(?, projects.saved_at, excluded.saved_at),
                edit_version = excluded.edit_version, snapshot_json = excluded.snapshot_json
        """, (
            project_id, project_path.stem, str(project_path), birth, now if changes or action else None,
            now if saved else modified, version, json.dumps(snapshot, ensure_ascii=True),
            now if saved else None,
        ))

        sync_timeline(connection, project_id, snapshot, version, now)
        for metadata in element_metadata or ():
            updated = connection.execute("""
                UPDATE project_elements SET source=?, analyze=?, analysis_data_json=COALESCE(?, analysis_data_json)
                WHERE element_id=? AND kind='adjustment_layer'
            """, (metadata["source"], json.dumps(metadata["analyze"], ensure_ascii=False),
                  metadata["analysis_data_json"], metadata["element_id"]))
            if updated.rowcount == 0 and action == "premiere_place_adjustment_layer":
                raise PremiereError("adjustment_layer_snapshot_missing", 502, "工程快照未包含已放置的调整图层。")
        if version != base_version:
            connection.execute("INSERT INTO project_revisions VALUES (?, ?, ?, ?, ?, ?, ?)", (
                project_id, version, base_version, "agent" if action else "premiere",
                action or "premiere_change", now, json.dumps(changes, ensure_ascii=True),
            ))
        return version


def changes_since(project_id: str, after_version: int) -> dict | None:
    """查询工程当前版本及指定版本之后的全部变更。"""
    if not database_exists():
        return None
    with read_connection() as connection:
        if not table_exists(connection, "project_revisions"):
            return None
        project = connection.execute("SELECT edit_version FROM projects WHERE project_id=?", (project_id,)).fetchone()
        if project is None:
            return None
        revisions = []
        for row in connection.execute(
            """SELECT edit_version, base_version, source, action, created_at, changes_json
               FROM project_revisions WHERE project_id=? AND edit_version>? ORDER BY edit_version""",
            (project_id, after_version),
        ):
            revision = dict(row)
            revision["changes"] = json.loads(revision.pop("changes_json"))
            revisions.append(revision)
        return {"project_id": project_id, "current_version": project["edit_version"], "changes": revisions}
