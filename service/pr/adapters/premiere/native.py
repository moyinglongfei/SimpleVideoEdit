from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from hashlib import file_digest
from os import replace
from pathlib import Path
from shutil import copy2
from uuid import uuid4
from xml.etree.ElementTree import ParseError

import py_premiere
from py_premiere.models.caption import read_font_size, write_font_size, write_payload_element

from exceptions import PremiereError
from model.pr_element import PlaceSubtitleArgs, PlaceTextArgs
from utils.text_layout import fit_text
from utils.time import seconds_to_frame_ticks, ticks_to_seconds, ticks_to_srt_timecode

from ..pymiere.connection import evaluate
from ..pymiere.premiere import LIFECYCLE_SCRIPT
from ..pymiere.process import premiere_pid


def _require_project_closed(path: Path) -> None:
    try:
        if premiere_pid() is None:
            return
        paths = evaluate(LIFECYCLE_SCRIPT, {"operation": "list_open"}, "paths", {}, timeout=(1, 3))["paths"]
        if not isinstance(paths, dict) or any(not isinstance(item, str) for item in paths.values()):
            raise ValueError("Expected a list of Premiere project paths")
        opened = {Path(item).resolve() for item in paths.values()}
    except (PremiereError, OSError, RuntimeError, ValueError) as error:
        raise PremiereError(
            "native_project_state_unknown", 409, "无法查询 Premiere 中打开的工程，请检查 Pymiere Link 后重试。",
        ) from error
    if path in opened:
        raise PremiereError(
            "native_project_is_open", 409, "请调用 pr_close_project 保存并关闭目标工程，再执行原生放置。",
        )


def _digest(path: Path) -> bytes:
    with path.open("rb") as file:
        return file_digest(file, "sha256").digest()


def _sequence(project, sequence_id: str | None):
    if sequence_id is not None:
        sequence = next((item for item in project.sequences if item.sequence_id == sequence_id), None)
    else:
        sequence = project.active_sequence
        if sequence is None and len(project.sequences) == 1:
            sequence = project.sequences[0]
    if sequence is None or not sequence.sequence_id:
        raise PremiereError("sequence_not_found", 404, "找不到目标序列，请明确传入 sequence_id。")
    if not sequence.timebase:
        raise PremiereError("invalid_sequence_timebase", 422, "目标序列缺少有效的帧时长。")
    return sequence


def _place_text(sequence, project_id: str, args: PlaceTextArgs, start: int, end: int) -> tuple[int, int, dict]:
    from service.pr.element.layout import layout_rectangle

    if args.video_track > len(sequence.video_tracks):
        raise PremiereError("track_not_found", 422, "目标视频轨不存在。")
    track = sequence.video_tracks[args.video_track - 1]
    if track.is_locked:
        raise PremiereError("track_locked", 409, "目标视频轨已锁定。")
    if any(start < item.end.ticks and end > item.start.ticks for item in (*track.clips, *track.transitions)):
        raise PremiereError("track_occupied", 409, "放置范围内已有片段或转场。")
    position = (args.position.x, args.position.y) if args.position is not None else (0.5, 0.5)
    font_family = args.font_family
    font_size = args.font_size if args.font_size is not None else 72
    fit_details = None
    if args.fit_box is not None or args.layout is not None:
        frame_size = sequence.frame_size
        if not frame_size or not all(frame_size):
            raise PremiereError("text_fit_frame_size_unavailable", 422, "无法读取目标序列的宽高。")
        width, height = frame_size
        rectangle = None
        if args.layout is not None:
            rectangle = layout_rectangle(args.layout, project_id, sequence.sequence_id)
            if (width, height) != (rectangle.canvas_width, rectangle.canvas_height):
                raise PremiereError("layout_canvas_size_changed", 409, "序列画布尺寸已变化，请同步工程并重新读取布局。")
            width_percent = rectangle.width / width * 100
            height_percent = rectangle.height / height * 100
            max_width, max_height = rectangle.width, rectangle.height
        else:
            assert args.fit_box is not None
            width_percent = args.fit_box.width_percent or 100
            height_percent = args.fit_box.height_percent or 100
            max_width, max_height = width * width_percent / 100, height * height_percent / 100
        font_family, font_size, (left, top, right, bottom) = fit_text(
            args.text, font_family, max_width, max_height,
            scale_percent=args.scale_percent if args.scale_percent is not None else 100,
            rotation_degrees=args.rotation_degrees or 0,
        )
        fit_details = {
            "width_percent": width_percent, "height_percent": height_percent,
            "estimated_width_px": round(right - left, 2), "estimated_height_px": round(bottom - top, 2),
        }
        if rectangle is not None:
            center = rectangle.center
            position = (center["x"] - (left + right) / (2 * width), center["y"] - (top + bottom) / (2 * height))
            fit_details["layout_id"] = rectangle.layout_id
    clip = track.add_graphic(args.text, start=py_premiere.Time(start), duration=py_premiere.Time(end - start),
                             name=args.name, position=position)
    component = clip.components["Text"]
    source_text = component["Source Text"]
    if font_family is not None:
        source_text.font_family = font_family
    payload, element = source_text._styled_text_payload()
    styled_payload = write_font_size(payload, font_size)
    write_payload_element(source_text._document, element, styled_payload)
    style = {
        "font_family": source_text.font_family, "font_size": read_font_size(styled_payload),
        "position": {"x": position[0], "y": position[1]},
    }
    if fit_details is not None:
        style["fit_box"] = fit_details
    for field, parameter_name in (
        ("scale_percent", "Scale"),
        ("rotation_degrees", "Rotation"),
        ("opacity_percent", "Opacity"),
    ):
        parameter = component[parameter_name]
        value = getattr(args, field)
        if value is not None:
            parameter.value = value
        style[field] = parameter.value
    return clip.start.ticks, clip.end.ticks, style


def _place_subtitle(project, sequence, args: PlaceSubtitleArgs, srt: Path, start: int, end: int) -> tuple[int, int, int]:
    text = "\n".join(line for line in args.text.splitlines() if line.strip())
    srt.write_text(f"1\n{ticks_to_srt_timecode(start)} --> {ticks_to_srt_timecode(end)}\n{text}\n\n", encoding="utf-8")
    item = project.import_files([srt])[0]
    track = sequence.create_caption_track(item)
    caption, = track.captions
    if args.font_family is not None:
        caption.font_family = args.font_family
    if args.font_size is not None:
        caption.font_size = args.font_size
    return len(sequence.caption_tracks), caption.start.ticks, caption.end.ticks


@contextmanager
def prepare_placement(path: Path, project_id: str, args: PlaceTextArgs | PlaceSubtitleArgs) -> Iterator[tuple[dict, Callable[[], None]]]:
    """先写入同目录的临时工程，通过检查后才替换原文件。"""
    _require_project_closed(path)
    token = uuid4().hex
    staged = path.with_name(f".{token}.prproj")
    backup = path.with_name(f".{token}.prproj.bak")
    srt = path.with_name(f"字幕-{token}.srt") if isinstance(args, PlaceSubtitleArgs) else None
    replaced = False
    committed = False
    try:
        try:
            original = _digest(path)
            project = py_premiere.parse(path).project
            if project.document_id is None or project.document_id.strip("{}").casefold() != project_id.strip("{}").casefold():
                raise PremiereError("project_mismatch", 409, "磁盘工程 ID 与当前工作间不一致。")
            sequence = _sequence(project, args.sequence_id)
            frame = sequence.timebase
            start = seconds_to_frame_ticks(args.placement_seconds, frame)
            duration = (max(frame, seconds_to_frame_ticks(args.placement_seconds + args.duration_seconds, frame) - start)
                        if args.script_item_id is not None else seconds_to_frame_ticks(args.duration_seconds, frame))
            if duration < frame:
                raise PremiereError("invalid_time", 422, "对齐后时长须至少一帧。")
            if start + duration > 2**63 - 1:
                raise PremiereError("invalid_time", 422, "时间超出 Premiere 工程可表示的范围。")
            text_style = None
            if isinstance(args, PlaceTextArgs):
                start, end, text_style = _place_text(sequence, project_id, args, start, start + duration)
                track_type, track_number, name, kind = "video", args.video_track, args.name, "text"
            else:
                assert srt is not None
                track_number, start, end = _place_subtitle(project, sequence, args, srt, start, start + duration)
                track_type, name, kind = "caption", args.text.splitlines()[0], "subtitle"
            if end <= start:
                raise PremiereError("invalid_time", 422, "Premiere 原生条目未取得有效的时间范围。")
            project.save(staged)
            py_premiere.parse(staged)
            updated_digest = _digest(staged)
        except (OSError, ValueError, KeyError, ParseError, NotImplementedError, OverflowError) as error:
            raise PremiereError("native_placement_failed", 422, f"py-premiere 无法写入此工程。{error}") from error

        def apply() -> None:
            nonlocal replaced
            _require_project_closed(path)
            try:
                copy2(path, backup)
                if _digest(backup) != original or _digest(path) != original:
                    raise PremiereError("native_project_changed", 409, "磁盘工程在放置期间已变化，请重新读取后再试。")
                replace(staged, path)
            except OSError as error:
                raise PremiereError("native_project_write_failed", 409, "无法替换工程文件，请确认目标工程已关闭，并检查目录权限。") from error
            replaced = True

        width, height = sequence.frame_size or (None, None)
        yield {
            "element_id": f"{project_id}:native:{token}", "clip_id": f"native:{token}", "kind": kind,
            "sequence_id": sequence.sequence_id, "sequence_name": sequence.name, "timebase": str(frame),
            "width": width, "height": height, "track_type": track_type, "track_number": track_number, "name": name,
            "start_ticks": str(start), "end_ticks": str(end), "start_seconds": ticks_to_seconds(start),
            "end_seconds": ticks_to_seconds(end), "text": args.text,
            **({"text_style": text_style} if text_style is not None else {}),
        }, apply
        committed = True
    finally:
        if replaced and not committed:
            try:
                if path.exists() and _digest(path) != updated_digest:
                    raise OSError("Project changed before rollback")
                replace(backup, path)
            except OSError as error:
                raise PremiereError("native_project_restore_failed", 502, "目录同步失败，原工程备份已保留。",
                                    details={"backup_path": str(backup)}) from error
        paths = [backup, staged, staged.with_name(staged.name + ".tmp")]
        if not committed and srt is not None:
            paths.append(srt)
        for temporary in paths:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
