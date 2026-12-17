from base64 import b64encode
from pathlib import Path
from tempfile import TemporaryDirectory

from service.workspace import set_current_target
from exceptions import PremiereError
from exceptions.premiere_tools import CAPTURE_FRAME_FAILURES, CREATE_SEQUENCE_FAILURES, SWITCH_SEQUENCE_FAILURES
from model.sequence import PrCaptureFrameArgs, CreateSequenceArgs, SwitchSequenceArgs
from service.pr.project import autosave_project
from service.pr.adapters.index import evaluate, get_workspace_project
from service.pr.adapters.pymiere.elements import indexed_values
from service.pr.adapters.pymiere.premiere import CAPTURE_FRAME_SCRIPT, CREATE_SEQUENCE_SCRIPT, SWITCH_SEQUENCE_SCRIPT
from utils.frame_preview import compose_frames, read_exported_frame
from utils.time import FRAME_RATES, rate_to_ticks, seconds_to_ticks, ticks_to_seconds


def create_sequence(args: CreateSequenceArgs) -> dict:
    """新建序列工具主入口。生成临时预设、创建序列并保存工程。"""
    project = get_workspace_project(args.project_id)

    numerator, denominator, time_display = FRAME_RATES[args.frame_rate]
    if args.drop_frame:
        time_display -= 1
    frame_ticks = rate_to_ticks(numerator, denominator)
    sample_ticks = rate_to_ticks(args.audio_sample_rate)
    frame_size = f"0,0,{args.width},{args.height}"

    with TemporaryDirectory(prefix="simplevideoedit-") as directory:
        preset = Path(directory) / "sequence.sqpreset"
        preset.write_text(
            f'''<?xml version="1.0" encoding="UTF-8"?>
<PremiereData Version="3">
  <SequencePreset ObjectRef="1"/>
  <SequencePreset ObjectID="1" ClassID="5e73dd7e-4f86-4917-80eb-08ddb2f4a5f3" Version="2">
    <VideoTimeDisplay>{time_display}</VideoTimeDisplay>
    <AudioTimeDisplay>200</AudioTimeDisplay>
    <VideoFrameRate>{frame_ticks}</VideoFrameRate>
    <VideoFrameSize>{frame_size}</VideoFrameSize>
    <VideoPixelAspectRatio>1,1</VideoPixelAspectRatio>
    <VideoFieldType>0</VideoFieldType>
    <AudioFrameRate>{sample_ticks}</AudioFrameRate>
    <AudioChannelType>1</AudioChannelType>
    <InitialNumberOfVideoTracks>{args.video_tracks}</InitialNumberOfVideoTracks>
    <InitialNumberOfStereoTracks>{args.audio_tracks}</InitialNumberOfStereoTracks>
    <EditingModeGUID.Win>9678AF98-A7B7-4bdb-B477-7AC9C8DF4A4E</EditingModeGUID.Win>
    <EditingModeGUID.Mac>795454d9-d3c2-429d-9474-923ab13b7018</EditingModeGUID.Mac>
    <PreviewPresetFileName.Win>QuickTime</PreviewPresetFileName.Win>
    <PreviewPresetVideoCodec.Win>1634755443</PreviewPresetVideoCodec.Win>
    <PreviewPresetFileName.Mac>QuickTime</PreviewPresetFileName.Mac>
    <PreviewPresetVideoCodec.Mac>1634755443</PreviewPresetVideoCodec.Mac>
    <PreviewVideoFrameSize>{frame_size}</PreviewVideoFrameSize>
  </SequencePreset>
</PremiereData>
''',
            encoding="utf-8",
        )
        result = evaluate(
            CREATE_SEQUENCE_SCRIPT,
            {
                **args.model_dump(),
                **project,
                "preset_path": str(preset),
                "frame_ticks": str(frame_ticks),
                "sample_ticks": str(sample_ticks),
                "time_display": time_display,
            },
            "sequence_id",
            CREATE_SEQUENCE_FAILURES,
            revision=True,
        )
    return autosave_project(project, result)


def switch_sequence(args: SwitchSequenceArgs) -> dict:
    """打开指定时间轴并确认活动序列。"""
    project = get_workspace_project(args.project_id)
    result = evaluate(
        SWITCH_SEQUENCE_SCRIPT, {**project, "sequence_id": args.sequence_id},
        "active_sequence_id", SWITCH_SEQUENCE_FAILURES, timeout=(1, 4),
    )
    set_current_target("pr", project["project_id"], result["active_sequence_id"])
    return result


def pr_capture_frame(args: PrCaptureFrameArgs) -> dict:
    """导出活动序列的指定画面，多帧时合成一张带时间标签的图。"""
    project = get_workspace_project(args.project_id)
    times = args.times_seconds if args.times_seconds is not None else [args.time_seconds]
    try:
        with TemporaryDirectory(prefix="simplevideoedit-frame-") as directory:
            stems = [Path(directory) / f"frame-{index}" for index in range(len(times))]
            requests = [
                {"time_ticks": str(seconds_to_ticks(time)) if time is not None else None, "output_stem": str(stem)}
                for time, stem in zip(times, stems, strict=True)
            ]
            result = evaluate(
                CAPTURE_FRAME_SCRIPT,
                {**project, "sequence_id": args.sequence_id, "requests": requests},
                "frames", CAPTURE_FRAME_FAILURES, timeout=(1, 50 if len(times) > 1 else 30),
            )
            frames = [
                {**frame, "time_seconds": ticks_to_seconds(frame["time_ticks"])}
                for _, frame in zip(times, indexed_values(result.pop("frames")), strict=True)
            ]
            if len(stems) == 1:
                png, width, height = read_exported_frame(stems[0])
                result.update(frames[0])
            else:
                png, width, height = compose_frames(stems, frames)
                result["frames"] = frames
    except (KeyError, OSError, TypeError, ValueError) as error:
        raise PremiereError("frame_export_failed", *CAPTURE_FRAME_FAILURES["frame_export_failed"]) from error
    return {
        **result,
        "width": width, "height": height, "mime_type": "image/png", "image_base64": b64encode(png).decode("ascii"),
    }
