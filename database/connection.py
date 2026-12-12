import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from sqlite3 import Error as DatabaseError

DATABASE_PATH = Path(__file__).resolve().parents[1] / "file_permissions.local.sqlite3"


@contextmanager
def read_connection() -> Iterator[sqlite3.Connection]:
    """使用只读连接读取同一事务快照。"""
    with closing(sqlite3.connect(f"{DATABASE_PATH.as_uri()}?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN")
        yield connection


@contextmanager
def write_connection() -> Iterator[sqlite3.Connection]:
    """串行取得写事务，成功提交，失败回滚。"""
    with closing(sqlite3.connect(DATABASE_PATH)) as connection, connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        yield connection


def database_exists() -> bool:
    return DATABASE_PATH.is_file()


def table_exists(connection: sqlite3.Connection, name: str) -> bool:
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,),
    ).fetchone() is not None


def initialize_database() -> None:
    """在同一事务中初始化应用所需的表。"""
    from .models import (
        CREATE_DOWNLOAD_CREDENTIALS,
        CREATE_EFFECTS,
        CREATE_OPERATION_LOG,
        CREATE_WORKSPACES,
        WORKSPACES_CURRENT_INDEX,
    )
    from .repositories.project_revisions import initialize_revisions

    with write_connection() as connection:
        initialize_revisions(connection)
        connection.execute("DROP TABLE IF EXISTS file_rules")
        connection.execute("DROP TABLE IF EXISTS file_policy")
        connection.execute(CREATE_WORKSPACES)
        connection.execute(WORKSPACES_CURRENT_INDEX)
        connection.execute(CREATE_OPERATION_LOG)
        connection.execute(CREATE_EFFECTS)
        connection.execute(CREATE_DOWNLOAD_CREDENTIALS)
