from base64 import b64encode
from io import BytesIO
from math import ceil, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from PIL import Image, ImageDraw, ImageFont

from exceptions import PremiereError
from exceptions.premiere_tools import CAPTURE_FRAME_FAILURES, CREATE_SEQUENCE_FAILURES, SWITCH_SEQUENCE_FAILURES
from model.sequence import CaptureFrameArgs, CreateSequenceArgs, SwitchSequenceArgs
from service.project import autosave_project
from service.adapters.index import evaluate, get_workspace_project
from service.adapters.pymiere.premiere import CAPTURE_FRAME_SCRIPT, CREATE_SEQUENCE_SCRIPT, SWITCH_SEQUENCE_SCRIPT
from utils.time import FRAME_RATES, TICKS_PER_SECOND, seconds_to_ticks


def create_sequence(args: CreateSequenceArgs) -> dict:
    """新建序列工具主入口。生成临时预设、创建序列并保存工程。"""
    project = get_workspace_project(args.project_id)

    numerator, denominator, time_display = FRAME_RATES[args.frame_rate]
    if args.drop_frame:
        time_display -= 1
    frame_ticks = TICKS_PER_SECOND * denominator // numerator
    sample_ticks = TICKS_PER_SECOND // args.audio_sample_rate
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
    return evaluate(
        SWITCH_SEQUENCE_SCRIPT, {**project, "sequence_id": args.sequence_id},
        "active_sequence_id", SWITCH_SEQUENCE_FAILURES, timeout=(1, 4),
    )


def _read_exported_frame(stem: Path) -> tuple[bytes, int, int]:
    paths = (stem.with_suffix(".png"), stem)
    deadline = monotonic() + 2
    while True:
        for path in paths:
            try:
                png = path.read_bytes()
            except OSError:
                continue
            if not (len(png) >= 45 and png.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR")
                    and png.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82")):
                continue
            width = int.from_bytes(png[16:20], "big")
            height = int.from_bytes(png[20:24], "big")
            if width and height:
                return png, width, height
        if monotonic() >= deadline:
            raise PremiereError("frame_export_failed", *CAPTURE_FRAME_FAILURES["frame_export_failed"])
        sleep(0.05)


def _compose_frames(stems: list[Path], frames: list[dict]) -> tuple[bytes, int, int]:
    first_png, width, height = _read_exported_frame(stems[0])
    scale = min(480 / width, 360 / height, 1)
    preview_width = max(1, round(width * scale))
    preview_height = max(1, round(height * scale))
    tile_width = max(240, preview_width)
    label_height, gap = 30, 8
    columns = ceil(sqrt(len(stems)))
    rows = ceil(len(stems) / columns)
    with Image.new(
        "RGB",
        (columns * (tile_width + gap) + gap, rows * (preview_height + label_height + gap) + gap),
        "#202227",
    ) as sheet:
        draw = ImageDraw.Draw(sheet)
        font = ImageFont.load_default(size=16)
        for index, (stem, frame) in enumerate(zip(stems, frames, strict=True)):
            png = first_png if index == 0 else _read_exported_frame(stem)[0]
            row, column = divmod(index, columns)
            x = gap + column * (tile_width + gap)
            y = gap + row * (preview_height + label_height + gap)
            label = f"{index + 1:02d}  {frame['timecode']}  |  {frame['time_seconds']:.3f}s"
            draw.text((x + 5, y + 5), label, font=font, fill="#ffffff")
            with Image.open(BytesIO(png)) as image:
                preview = image.convert("RGBA")
                preview.thumbnail((preview_width, preview_height), Image.Resampling.LANCZOS)
                sheet.paste(preview, (x + (tile_width - preview.width) // 2, y + label_height), preview)
        output = BytesIO()
        sheet.save(output, format="PNG")
        return output.getvalue(), sheet.width, sheet.height


def capture_frame(args: CaptureFrameArgs) -> dict:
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
                {**frame, "time_seconds": int(frame["time_ticks"]) / TICKS_PER_SECOND}
                for _, frame in zip(times, result.pop("frames"), strict=True)
            ]
            if len(stems) == 1:
                png, width, height = _read_exported_frame(stems[0])
                result.update(frames[0])
            else:
                png, width, height = _compose_frames(stems, frames)
                result["frames"] = frames
    except (KeyError, OSError, TypeError, ValueError) as error:
        raise PremiereError("frame_export_failed", *CAPTURE_FRAME_FAILURES["frame_export_failed"]) from error
    return {
        **result,
        "width": width, "height": height, "mime_type": "image/png", "image_base64": b64encode(png).decode("ascii"),
    }
