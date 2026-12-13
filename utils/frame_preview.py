from io import BytesIO
from math import ceil, sqrt
from pathlib import Path
from time import monotonic, sleep

from PIL import Image, ImageDraw, ImageFont


def read_exported_frame(stem: Path) -> tuple[bytes, int, int]:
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
            raise OSError("PNG frame was not exported")
        sleep(0.05)


def compose_frames(stems: list[Path], frames: list[dict]) -> tuple[bytes, int, int]:
    first_png, width, height = read_exported_frame(stems[0])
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
            png = first_png if index == 0 else read_exported_frame(stem)[0]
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
