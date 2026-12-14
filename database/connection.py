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
    """在同一事务中创建当前结构缺少的表和索引。"""
    from .models import (
        CREATE_AE_COMPOSITION,
        CREATE_AE_EFFECTS,
        CREATE_AE_LAYER,
        CREATE_AE_PROJECT,
        CREATE_AE_REVISIONS,
        CREATE_CHAPTERS,
        CREATE_CLIPS,
        CREATE_DOWNLOAD_CREDENTIALS,
        CREATE_EFFECTS,
        CREATE_ELEMENTS,
        CREATE_OPERATION_LOG,
        CREATE_PR_PROJECT,
        CREATE_PROJECT_BINS,
        CREATE_PROJECT_FOLDER,
        CREATE_REVISIONS,
        CREATE_SCRIPT_ITEMS,
        CREATE_SCRIPTS,
        CREATE_SEQUENCES,
        CREATE_WORKSPACES,
        SCRIPT_OWNER_TRIGGERS,
        WORKSPACES_CURRENT_INDEX,
    )

    with write_connection() as connection:
        for statement in (
            CREATE_PR_PROJECT, CREATE_AE_PROJECT, CREATE_AE_REVISIONS, CREATE_AE_COMPOSITION, CREATE_PROJECT_FOLDER,
            CREATE_ELEMENTS, CREATE_AE_LAYER, CREATE_AE_EFFECTS,
            CREATE_SEQUENCES, CREATE_CLIPS, CREATE_PROJECT_BINS, CREATE_REVISIONS,
            CREATE_SCRIPTS, CREATE_CHAPTERS, CREATE_SCRIPT_ITEMS, *SCRIPT_OWNER_TRIGGERS,
            CREATE_WORKSPACES, WORKSPACES_CURRENT_INDEX, CREATE_OPERATION_LOG, CREATE_EFFECTS, CREATE_DOWNLOAD_CREDENTIALS,
        ):
            connection.execute(statement)
