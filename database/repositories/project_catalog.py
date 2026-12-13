import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from exceptions import PremiereError
from exceptions.premiere_tools import SWITCH_PROJECT_FAILURES

from ..connection import database_exists, read_connection, table_exists
from .operation_log import project_operations
from .project_timeline import read_timeline
from .scripts import read_scripts


def _timestamp(value: datetime) -> str:
    """将时间格式化为毫秒精度的 ISO 8601 字符串。"""
    return value.isoformat(timespec="milliseconds")


def _file_times(path: Path) -> tuple[str | None, str | None]:
    """读取工程文件的创建时间和最后修改时间。"""
    try:
        stat = path.stat()
    except OSError:
        return None, None
    birthtime = getattr(stat, "st_birthtime", stat.st_ctime if os.name == "nt" else None)
    created = _timestamp(datetime.fromtimestamp(birthtime, timezone.utc)) if birthtime is not None else None
    return created, _timestamp(datetime.fromtimestamp(stat.st_mtime, timezone.utc))


@contextmanager
def _read_catalog() -> Iterator[sqlite3.Connection | None]:
    """提供一次只读项目目录查询所需的数据库连接。"""
    if not database_exists():
        yield None
        return
    with read_connection() as connection:
        yield connection if table_exists(connection, "pr_project") else None


def list_projects() -> list[dict[str, Any]]:
    """列出项目及其元素和序列数量。"""
    with _read_catalog() as connection:
        if connection is None:
            return []
        projects = connection.execute("""
            SELECT pr_project.*,
                   (SELECT COUNT(*) FROM project_elements AS e
                    WHERE EXISTS (SELECT 1 FROM json_each(e.pr_project_bins_json) AS p
                                  WHERE p.key=pr_project.project_id)) AS element_count,
                   (SELECT COUNT(*) FROM project_sequences WHERE project_id=pr_project.project_id) AS sequence_count
            FROM pr_project
            ORDER BY COALESCE(pr_project.edited_at, pr_project.saved_at, pr_project.created_at) DESC, pr_project.name
        """)
        result = []
        for row in projects:
            project = dict(row)
            project.pop("snapshot_json", None)
            result.append(project)
        return result


def get_project_path(project_id: str) -> str | None:
    """读取指定工程登记的路径。"""
    with _read_catalog() as connection:
        if connection is None:
            return None
        row = connection.execute("SELECT path FROM pr_project WHERE project_id=?", (project_id,)).fetchone()
        return row["path"] if row else None


def registered_project_path(project_id: str) -> Path:
    """查找已登记工程的路径。"""
    path = get_project_path(project_id)
    if path is None:
        raise PremiereError("project_not_found", *SWITCH_PROJECT_FAILURES["project_not_found"])
    return Path(path).resolve()


def get_project_details(project_id: str) -> dict[str, Any] | None:
    """读取项目、脚本、序列、素材元素、片段和操作记录。"""
    with _read_catalog() as connection:
        if connection is None:
            return None
        project = connection.execute("SELECT * FROM pr_project WHERE project_id = ?", (project_id,)).fetchone()
        if project is None:
            return None
        project_data = dict(project)
        snapshot = json.loads(project_data.pop("snapshot_json", None) or "{}")
        sequences = []
        for row in connection.execute("""
            SELECT sequence_id, name, width, height, timebase, settings_json
            FROM project_sequences WHERE project_id=? ORDER BY rowid
        """, (project_id,)):
            sequence = dict(row)
            sequence["settings"] = json.loads(sequence.pop("settings_json"))
            details = snapshot.get("sequences", {}).get(sequence["sequence_id"], {})
            sequence.update({key: details[key] for key in ("tracks", "transitions") if key in details})
            sequences.append(sequence)
        return {
            "project": project_data,
            "sequences": sequences,
            "scripts": read_scripts(connection, project_id),
            **read_timeline(connection, project_id),
            "operations": project_operations(connection, project_id, project["path"]),
        }
