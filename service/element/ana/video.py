import json
from fractions import Fraction
from math import isfinite
from pathlib import Path
from subprocess import CalledProcessError, TimeoutExpired, run
from tempfile import TemporaryDirectory
from uuid import uuid4

from exceptions import PremiereError
from model.pr_element import AnalyzeMediaArgs
from utils.media_cache import media_cache_directory

from .audio import _read_audio_analysis


def _ffmpeg(program: str, arguments: list, *, timeout: int = 45) -> bytes:
    try:
        return run([program, "-v", "error", *map(str, arguments)], check=True,
                   capture_output=True, timeout=timeout).stdout
    except FileNotFoundError as error:
        raise PremiereError("ffmpeg_unavailable", 503, "请安装 FFmpeg 和 ffprobe，并加入 PATH。") from error
    except TimeoutExpired as error:
        raise PremiereError("video_analysis_timeout", 504, "视频处理超时，请缩短分析范围。") from error
    except (OSError, CalledProcessError) as error:
        raise PremiereError("video_analysis_failed", 422, "FFmpeg 无法读取或转换该素材。") from error


def probe_media(path: Path) -> dict:
    return json.loads(_ffmpeg("ffprobe", [
        "-protocol_whitelist", "file,pipe", "-of", "json", "-show_streams", "-show_format", path,
    ]))


def _number(value, default=None):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if isfinite(result) else default


def video_stream(info: dict) -> dict | None:
    return next((stream for stream in info.get("streams", []) if stream["codec_type"] == "video"
                 and not stream.get("disposition", {}).get("attached_pic")), None)


def _video_metadata(info: dict, stream: dict) -> dict:
    try:
        fps = float(Fraction(stream.get("avg_frame_rate", "0/0"))) or None
    except (ValueError, ZeroDivisionError):
        fps = None
    return {
        "width": stream["width"], "height": stream["height"], "fps": fps,
        "duration_seconds": _number(info.get("format", {}).get("duration"), _number(stream.get("duration"))),
        "frame_count": int(stream["nb_frames"]) if str(stream.get("nb_frames", "")).isdigit() else None,
        "has_audio": any(item["codec_type"] == "audio" for item in info["streams"]),
    }


def _frame_span(path: Path, info: dict, stream: dict, start: int, end: int | None) -> tuple[float, float | None, int]:
    raw = _ffmpeg("ffprobe", [
        "-protocol_whitelist", "file,pipe", "-select_streams", stream["index"], "-show_frames",
        "-show_entries", "frame=best_effort_timestamp_time,duration_time", "-of", "json", path,
    ], timeout=75)
    frames = json.loads(raw).get("frames", [])
    end = end if end is not None else len(frames)
    if not 0 <= start < end <= len(frames):
        raise PremiereError("video_frame_range_invalid", 422, "指定的帧范围超出视频边界。",
                            details={"frame_count": len(frames)})
    origin = _number(info.get("format", {}).get("start_time"), 0)
    start_at = _number(frames[start].get("best_effort_timestamp_time"))
    if end < len(frames):
        end_at = _number(frames[end].get("best_effort_timestamp_time"))
    else:
        last_at = _number(frames[-1].get("best_effort_timestamp_time"))
        last_duration = _number(frames[-1].get("duration_time"))
        end_at = last_at + last_duration if last_at is not None and last_duration else None
    if start_at is None or (end < len(frames) and end_at is None):
        raise PremiereError("video_frame_timestamps_unavailable", 422, "无法读取指定视频帧的时间戳。")
    start_at = max(0, start_at - origin)
    end_at = end_at - origin if end_at is not None else None
    if end_at is not None and end_at <= start_at:
        raise PremiereError("video_frame_timestamps_unavailable", 422, "指定范围的视频帧时间戳无法用于截取。")
    return start_at, end_at, end


def analyze_video(path: Path, args: AnalyzeMediaArgs, info: dict) -> dict:
    """保留源视频，截取并压缩供多模态查看的副本，再分析其音轨。"""
    stream = video_stream(info)
    if stream is None:
        raise PremiereError("video_stream_missing", 422, "素材没有可分析的视频轨。")
    original = _video_metadata(info, stream)
    resolution = args.video_resolution or 640
    start_frame = args.start_frame or 0
    end_frame = args.end_frame if args.end_frame is not None else original["frame_count"]
    start_at, end_at = 0.0, original["duration_seconds"]
    interval = []
    if args.start_frame is not None or args.end_frame is not None:
        start_at, end_at, end_frame = _frame_span(path, info, stream, start_frame, args.end_frame)
        interval = ["-ss", str(start_at)]
    duration = ["-t", str(end_at - start_at)] if interval and end_at is not None and end_at > start_at else []
    size = f"max(2,min(iw,{resolution}))", f"max(2,min(ih,{resolution}))"
    scale = f"scale='{size[0]}':'{size[1]}':force_original_aspect_ratio=decrease:force_divisible_by=2"
    folder = media_cache_directory("video")
    destination = folder / str(uuid4())
    audio = None
    with TemporaryDirectory(dir=folder, prefix=".analysis-") as temporary:
        stage = Path(temporary)
        ready = stage / "preview"
        ready.mkdir()
        preview = ready / "preview.mp4"
        _ffmpeg("ffmpeg", [
            "-nostdin", *interval, "-protocol_whitelist", "file,pipe", "-i", path, *duration,
            "-map", f"0:{stream['index']}", "-map", "0:a:0?", "-vf", scale, "-c:v", "libx264",
            "-preset", "fast", "-crf", "23", "-pix_fmt", "yuv420p", "-fps_mode", "vfr",
            "-c:a", "aac", "-movflags", "+faststart", preview,
        ], timeout=120)
        preview_info = probe_media(preview)
        preview_stream = video_stream(preview_info)
        if preview_stream is None:
            raise PremiereError("video_preview_empty", 422, "指定帧范围未生成可播放的画面。")
        metadata = _video_metadata(preview_info, preview_stream)
        if args.analyze_audio is not False and metadata["has_audio"]:
            wav = stage / "audio.wav"
            try:
                _ffmpeg("ffmpeg", ["-nostdin", "-i", preview, "-vn", "-ac", 1, "-ar", 22050, "-c:a", "pcm_s16le", wav])
                description, data = _read_audio_analysis(wav)
                audio = {"analyze": description, "analysis_data": data, "time_origin": "preview_start"}
            except PremiereError as error:
                audio = {"error": {"code": error.code, "message": str(error)}}
        ready.rename(destination)
    result_path = destination / "preview.mp4"
    return {
        "kind": "video", "source_path": str(path), "source": original,
        "preview": {"path": str(result_path), "uri": result_path.as_uri(), "mime_type": "video/mp4", **metadata},
        "range": {"start_frame": start_frame, "end_frame": end_frame, "start_seconds": start_at, "end_seconds": end_at},
        "audio_analysis": audio,
        "video_understanding": {"video_path": str(result_path), "time_offset_seconds": start_at},
    }
