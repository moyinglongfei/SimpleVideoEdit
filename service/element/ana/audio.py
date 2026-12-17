from pathlib import Path
from typing import Any

from database.repositories.project_catalog import registered_project_path
from database.repositories.project_timeline import find_analysis_element, has_audio_analysis, save_audio_analysis
from exceptions import PremiereError
from model.pr_element import AnalyzeAudioArgs
from tools.runtime.operation_log import record_project_path


def _read_audio_analysis(path: Path) -> tuple[str, dict]:
    """解码一次音频，用同一条起音强度曲线分析节拍和起音。"""
    import librosa
    import numpy as np
    from soundfile import LibsndfileError

    try:
        samples, sample_rate = librosa.load(path, sr=None, mono=True)
        strength = librosa.onset.onset_strength(y=samples, sr=sample_rate)
        tempo, beats = librosa.beat.beat_track(onset_envelope=strength, sr=sample_rate, units="time")
        onsets = librosa.onset.onset_detect(onset_envelope=strength, sr=sample_rate, units="time")
    except (OSError, LibsndfileError, ValueError, librosa.util.exceptions.ParameterError) as error:
        raise PremiereError("audio_analysis_failed", 422, "无法读取或分析此音频文件。") from error
    duration = float(librosa.get_duration(y=samples, sr=sample_rate))
    bpm = float(np.asarray(tempo).item())
    tempo_description = f"估算速度为 {bpm:.1f} BPM" if bpm > 0 else "未测出稳定速度"
    description = (
        f"音频时长 {duration:.2f} 秒，采样率 {sample_rate} Hz。"
        f"{tempo_description}，检测到 {len(beats)} 个节拍和 {len(onsets)} 个起音点。"
    )
    return description, {
        "duration_seconds": duration,
        "sample_rate_hz": int(sample_rate),
        "bpm": bpm,
        "beat_times_seconds": beats.tolist(),
        "onset_times_seconds": onsets.tolist(),
    }


def analyze_audio(args: AnalyzeAudioArgs) -> dict[str, Any]:
    """音频分析主入口。统一复用缓存、分析节拍和起音并登记素材。"""
    from service.workspace import require_workspace_project_id

    project_id = require_workspace_project_id(args.project_id)
    record_project_path(registered_project_path(project_id))
    try:
        path = Path(args.media_path).resolve() if args.media_path is not None else None
    except (OSError, ValueError, RuntimeError) as error:
        raise PremiereError("invalid_audio_path", 422, "音频路径无效。") from error
    element = find_analysis_element(path=path, element_id=args.element_id)
    if args.element_id is not None and element is None:
        raise PremiereError("element_not_found", 404, "找不到指定的素材元素。")
    if not args.force and element is not None and has_audio_analysis(element["analysis_data"]):
        description, data = element["analyze"], element["analysis_data"]
        if project_id in element["project_ids"]:
            return {"project_id": project_id, "element_id": element["element_id"],
                    "analyze": description, "analysis_data": data, "cached": True}
    else:
        if path is None and element is not None and element["path"]:
            path = Path(element["path"])
        if path is None:
            raise PremiereError("audio_source_required", 422, "该元素没有可读取的本地音频。")
        if not path.is_file():
            raise PremiereError("audio_file_not_found", 404, "找不到本地音频文件。")
        description, data = _read_audio_analysis(path)
    result = save_audio_analysis(
        project_id, path=path, element_id=args.element_id, analyze=description, analysis_data=data, force=args.force,
    )
    return {"project_id": project_id, **result}
