from ..connection import read_connection, write_connection
from ..models import utc_timestamp


def replace_effects(premiere_version: str, video_effects: list[str], video_transitions: list[str]) -> str:
    """在同一事务中替换两类效果，返回同步时间。"""
    synced_at = utc_timestamp()
    with write_connection("effects:pr") as connection:
        connection.execute("DELETE FROM pr_effect")
        connection.executemany(
            "INSERT INTO pr_effect (category, name, premiere_version, synced_at) VALUES (?, ?, ?, ?)",
            ((category, name, premiere_version, synced_at)
             for category, names in (("video_effect", video_effects), ("video_transition", video_transitions))
             for name in names),
        )
    return synced_at


def list_effects() -> list[dict[str, str]]:
    """读取上次成功同步的效果目录。"""
    with read_connection() as connection:
        return [dict(row) for row in connection.execute(
            "SELECT category, name, premiere_version, synced_at FROM pr_effect ORDER BY category, name COLLATE NOCASE, name",
        )]
