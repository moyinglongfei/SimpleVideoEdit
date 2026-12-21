"""分析图片、视频和音频。"""

from pathlib import Path

from PIL import Image

from exceptions import PremiereError
from model.pr_element import AnalyzeAudioArgs, AnalyzeMediaArgs, TrackVideoArgs
from utils.file_names import file_type

from .audio import _read_audio_analysis, analyze_audio
from .image import analyze_images
from .video import analyze_video, probe_media, video_stream


def _media_path(raw: str) -> Path:
    try:
        path = Path(raw)
        if not path.is_absolute():
            raise ValueError("Expected an absolute path")
        path = path.resolve()
        exists = path.is_file()
    except (OSError, ValueError, RuntimeError) as error:
        raise PremiereError("invalid_media_path", 422, "请输入可用的本地素材绝对路径。") from error
    if not exists:
        raise PremiereError("media_file_not_found", 404, "找不到指定的素材文件。")
    return path


def _media_kind(path: Path) -> tuple[str, dict | None]:
    kind = file_type(path)
    if kind in {"image", "audio"}:
        return kind, None
    if kind != "video":
        try:
            with Image.open(path) as image:
                image.verify()
            return "image", None
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            pass
    try:
        info = probe_media(path)
    except PremiereError as error:
        if kind == "video" or error.code != "video_analysis_failed":
            raise
        return "other", None
    if video_stream(info) is not None:
        return "video", info
    if any(item["codec_type"] == "audio" for item in info["streams"]):
        return "audio", info
    return "other", None


def analyze_media(args: AnalyzeMediaArgs) -> dict:
    """按素材类型返回可供模型理解的预览和分析数据。"""
    from service.workspace import get_current_workspace, require_workspace_project_id

    if args.project_id is not None:
        require_workspace_project_id(args.project_id)
    if args.media_paths is not None:
        raw_paths = args.media_paths
    else:
        assert args.media_path is not None
        raw_paths = [args.media_path]
    paths = [_media_path(path) for path in raw_paths]
    detected = [_media_kind(path) for path in paths]
    if all(kind == "image" for kind, _ in detected):
        return analyze_images(paths, args.image_max_dimension, args.image_quality)
    if args.media_paths is not None:
        raise PremiereError("media_batch_images_required", 422, "media_paths 仅支持拼接图片，请用 media_path 单独分析音频或视频。")
    path, (kind, info) = paths[0], detected[0]
    if kind == "video":
        assert info is not None
        return analyze_video(path, args, info)
    if kind == "audio":
        workspace = get_current_workspace()
        if workspace is not None and workspace.pr_project_id is not None:
            data = analyze_audio(AnalyzeAudioArgs(project_id=args.project_id, media_path=str(path), force=args.force))
        else:
            description, analysis = _read_audio_analysis(path)
            data = {"analyze": description, "analysis_data": analysis, "cached": False}
        return {"kind": kind, "source_path": str(path), **data}
    raise PremiereError("media_analysis_unsupported", 422, "仅支持图片、音频和视频素材。")


def track_video(args: TrackVideoArgs) -> dict:
    path = _media_path(args.media_path)
    try:
        from .tracking import track_frames
    except ImportError as error:
        raise PremiereError("opencv_unavailable", 503, "无法加载 OpenCV，请安装 opencv-python-headless。") from error
    return track_frames(path, args)


__all__ = ["analyze_audio", "analyze_media", "track_video"]
