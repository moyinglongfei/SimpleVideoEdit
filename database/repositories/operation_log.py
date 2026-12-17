import json
import sqlite3
from typing import Any

from ..connection import database_exists, read_connection, table_exists, write_connection
from ..models import CREATE_OPERATION_LOG, Operation, utc_timestamp


def insert_operation(operation: Operation) -> None:
    """将一条操作记录写入 SQLite。"""
    with write_connection("operations") as connection:
        if project_id := operation.arguments.get("project_id"):
            connection.resources.add(f"operations:{project_id}")
        elif operation.project_path:
            project = connection.execute("SELECT project_id FROM pr_project WHERE path=?", (operation.project_path,)).fetchone()
            if project:
                connection.resources.add(f"operations:{project[0]}")
        if not table_exists(connection, "operation_log"):
            connection.execute(CREATE_OPERATION_LOG)
        connection.execute(
            """INSERT INTO operation_log
               (action, project_path, arguments_json, status, error_code, started_at, finished_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (operation.action, operation.project_path, json.dumps(operation.arguments, ensure_ascii=False),
             operation.status, operation.error_code, operation.started_at, utc_timestamp()),
        )


def recent_operations(limit: int, before_id: int | None = None) -> list[dict[str, Any]]:
    """按时间倒序读取操作记录。"""
    if not database_exists():
        return []
    with read_connection() as connection:
        if before_id is not None:
            return _read_operations(connection, "SELECT * FROM operation_log WHERE id < ? ORDER BY id DESC LIMIT ?",
                                    (before_id, limit))
        return _read_operations(connection, "SELECT * FROM operation_log ORDER BY id DESC LIMIT ?", (limit,))


def project_operations(connection: sqlite3.Connection, project_id: str, project_path: str) -> list[dict[str, Any]]:
    """按工程 ID 或路径查询同一快照中的操作记录。"""
    return _read_operations(connection, """
        SELECT * FROM operation_log
        WHERE json_extract(arguments_json, '$.project_id') = ?
           OR (project_path = ? AND json_extract(arguments_json, '$.project_id') IS NULL)
        ORDER BY id DESC
    """, (project_id, project_path))


def _read_operations(connection: sqlite3.Connection, sql: str, params: tuple) -> list[dict[str, Any]]:
    if not table_exists(connection, "operation_log"):
        return []
    records = [dict(row) for row in connection.execute(sql, params)]
    for record in records:
        record["arguments"] = json.loads(record.pop("arguments_json"))
    return records
