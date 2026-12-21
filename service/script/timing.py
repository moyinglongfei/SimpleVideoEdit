from database.repositories.scripts import get_script_item_placement
from exceptions import AfterEffectsError, PremiereError
from model.script import ChapterDraft, ScriptItemDraft, TimelineId
from model.workspace import ProjectType
from utils.time import TICKS_PER_SECOND, seconds_to_ticks, ticks_to_seconds


def _quick_subtitle_ticks(text: str) -> int:
    characters = sum(character.isalnum() for character in text)
    return max(TICKS_PER_SECOND, characters * (TICKS_PER_SECOND // 6))


_AUTO_DURATION = {"快速字幕": _quick_subtitle_ticks}


def resolve_placement(project_id: str, script_item_id: str, timeline_id: TimelineId | None, *, project_type: ProjectType) -> dict:
    placement = get_script_item_placement(project_id, script_item_id, project_type=project_type)
    item_timeline = placement.pop("timeline_id")
    error = PremiereError if project_type == "pr" else AfterEffectsError
    if item_timeline is not None and timeline_id is not None and item_timeline != timeline_id:
        raise error("script_timeline_mismatch", 409, "脚本条目关联的时间轴与放置目标不一致。")
    if placement["placement_seconds"] < 0 or placement["duration_seconds"] <= 0:
        raise error("invalid_time", 422, "脚本条目的时间范围无效。")
    target = "sequence_id" if project_type == "pr" else "comp_id"
    return {**placement, target: item_timeline if item_timeline is not None else timeline_id}


def item_duration_ticks(item: ScriptItemDraft, **location: int) -> int:
    if item.duration_seconds is not None:
        duration = seconds_to_ticks(item.duration_seconds)
    else:
        estimate = _AUTO_DURATION.get(item.type)
        if estimate is None:
            raise PremiereError("chapter_duration_required", 422, "该条目类型需要明确提供持续秒数。",
                                details={**location, "type": item.type})
        duration = estimate(item.text)
    if duration == 0:
        raise PremiereError("chapter_duration_too_short", 422, "条目时长不足一个 tick。", details=location)
    return duration


def _time_item(item: ScriptItemDraft, start: int, chapter_position: int, position: int) -> tuple[dict, int]:
    location = {"chapter_position": chapter_position, "position": position}
    duration = item_duration_ticks(item, **location)
    end = start + duration
    try:
        end_seconds = ticks_to_seconds(end)
    except OverflowError:
        raise PremiereError("chapter_time_out_of_range", 422, "脚本累计时长超出可存储的范围。", details=location) from None
    return {
        "position": position,
        "text": item.text,
        "type": item.type,
        "start_seconds": ticks_to_seconds(start),
        "end_seconds": end_seconds,
        "start_ticks": str(start),
        "end_ticks": str(end),
        "timeline_id": item.timeline_id,
        "scene_layout_id": item.scene_layout_id,
    }, end


def time_chapters(chapters: list[ChapterDraft], timeline_id: TimelineId | None = None) -> list[dict]:
    """跨章节累加条目时长，统一生成秒数和 ticks。"""
    start = 0
    rows = []
    for chapter_position, chapter in enumerate(chapters, start=1):
        items = []
        for position, item in enumerate(chapter.items, start=1):
            row, start = _time_item(item, start, chapter_position, position)
            if row["timeline_id"] is None and "timeline_id" not in item.model_fields_set:
                row["timeline_id"] = timeline_id
            items.append(row)
        rows.append({"name": chapter.name, "position": chapter_position, "items": items})
    return rows
