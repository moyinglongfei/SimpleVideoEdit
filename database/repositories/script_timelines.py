import sqlite3
from collections import defaultdict

from exceptions import PremiereError
from model.workspace import ProjectType
from utils.time import seconds_to_ticks, ticks_to_seconds


def project_timelines(connection: sqlite3.Connection, project_id: str, host: ProjectType) -> dict:
    query = ("SELECT sequence_id AS id, name FROM sequence WHERE project_id=?" if host == "pr"
             else "SELECT comp_id AS id, name FROM composition WHERE project_id=?")
    return {row["id"]: dict(row) for row in connection.execute(query, (project_id,))}


def require_script_timeline(timelines: dict, timeline_id: str | int | None) -> None:
    if timeline_id is not None and timeline_id not in timelines:
        raise PremiereError("script_timeline_not_found", 422, "请选择脚本所属工程内的序列或合成。")


def resolve_script_timeline_id(item: dict, timelines: dict, project_id: str, host: ProjectType):
    stored = item["timeline_id"]
    if stored is not None:
        return str(stored) if host == "pr" else int(stored)
    scene = item["scene_layout"]
    if scene and scene["project_id"] == project_id:
        selected = scene["sequence_id" if host == "pr" else "comp_id"]
        if selected is not None:
            return selected
    return next(iter(timelines)) if len(timelines) == 1 else None


def _placements(connection: sqlite3.Connection, project_id: str, host: ProjectType, ids: set) -> dict:
    if not ids:
        return {}
    if host == "pr":
        query = """
            SELECT c.sequence_id AS timeline_id, c.start_ticks AS start, c.end_ticks AS end, e.element_id, e.kind
            FROM clip c JOIN element e USING (element_id) WHERE c.project_id=?
            ORDER BY c.start_seconds, c.end_seconds, e.element_id
        """
        to_ticks = int
    else:
        query = """
            SELECT l.comp_id AS timeline_id, l.in_point_seconds AS start, l.out_point_seconds AS end, e.element_id, e.kind
            FROM layer l JOIN element e USING (element_id) WHERE l.project_id=? AND e.path IS NOT NULL
            ORDER BY l.in_point_seconds, l.out_point_seconds, e.element_id
        """
        to_ticks = seconds_to_ticks
    spans = defaultdict(list)
    for row in connection.execute(query, (project_id,)):
        if row["timeline_id"] not in ids:
            continue
        start, end = to_ticks(row["start"]), to_ticks(row["end"])
        if start < end:
            spans[row["timeline_id"]].append((start, end, row["element_id"], row["kind"] == "audio"))
    return spans


def attach_timeline_materials(connection: sqlite3.Connection, project_id: str, host: ProjectType, items: list[dict]) -> None:
    """从同一数据库快照匹配时间轴素材，以半开区间判断重叠。"""
    if not items:
        return
    timelines = project_timelines(connection, project_id, host)
    used = set()
    for item in items:
        selected = resolve_script_timeline_id(item, timelines, project_id, host)
        if item["timeline_id"] is not None:
            item["timeline_id"] = selected
        item["timeline"] = timelines.get(selected)
        if item["timeline"] is not None:
            used.add(selected)

    placements = _placements(connection, project_id, host, used)
    for item in items:
        start, end = int(item.pop("start_ticks")), int(item.pop("end_ticks"))
        item["placement_seconds"] = item["start_seconds"]
        item["duration_seconds"] = ticks_to_seconds(end - start)
        audio, other = set(), set()
        if timeline := item["timeline"]:
            for clip_start, clip_end, asset, is_audio in placements.get(timeline["id"], ()):
                if clip_start >= end:
                    break
                if clip_end > start:
                    (audio if is_audio else other).add(asset)
        item["audio_element_ids"] = sorted(audio)
        item["other_element_ids"] = sorted(other)
