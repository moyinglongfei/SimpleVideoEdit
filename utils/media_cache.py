from datetime import date
from pathlib import Path


def media_cache_directory(kind: str) -> Path:
    """返回指定素材分类当天的缓存目录。"""
    directory = Path(__file__).resolve().parents[1] / "cache" / kind / date.today().isoformat()
    directory.mkdir(parents=True, exist_ok=True)
    return directory
