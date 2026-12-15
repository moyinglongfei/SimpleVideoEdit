from database.connection import DatabaseError
from database.repositories.pr_effects import list_effects as list_effects
from database.repositories.pr_effects import replace_effects
from exceptions import PremiereError
from exceptions.premiere_tools import EFFECT_CATALOG_FAILURES


def store_effects(premiere_version: str, video_effects: list[str], video_transitions: list[str]) -> str:
    """保存 Premiere 效果目录，并将数据库错误转换为工具错误。"""
    try:
        return replace_effects(premiere_version, video_effects, video_transitions)
    except (OSError, DatabaseError) as error:
        raise PremiereError("effect_catalog_storage_failed", *EFFECT_CATALOG_FAILURES["effect_catalog_storage_failed"]) from error
