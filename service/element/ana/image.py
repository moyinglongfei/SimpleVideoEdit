from base64 import b64encode
from io import BytesIO
from math import ceil, sqrt
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from exceptions import PremiereError


def analyze_images(paths: list[Path], max_dimension: int | None, quality: int | None) -> dict:
    """读取原图信息，同尺寸约束下生成单张预览或编号拼图。"""
    count = len(paths)
    limit = max_dimension or (1024 if count == 1 else 1280)
    columns = ceil(sqrt(count))
    tile = limit // columns
    label = min(28, tile // 4)
    results = []
    try:
        with Image.new("RGB", (tile * columns, tile * ceil(count / columns)), "#202227") as sheet:
            draw = ImageDraw.Draw(sheet)
            font = ImageFont.load_default(size=min(15, label))
            for index, path in enumerate(paths):
                with Image.open(path) as original:
                    oriented = ImageOps.exif_transpose(original)
                    preview = oriented.convert("RGBA")
                    preview.thumbnail((tile, tile if count == 1 else tile - label), Image.Resampling.LANCZOS)
                    results.append({
                        "index": index + 1, "path": str(path), "filename": path.name, "format": original.format,
                        "width": oriented.width, "height": oriented.height, "size_bytes": path.stat().st_size,
                    })
                if count == 1:
                    canvas = preview
                else:
                    row, column = divmod(index, columns)
                    x, y = column * tile, row * tile
                    draw.text((x + 4, y), str(index + 1), font=font, fill="white")
                    sheet.paste(preview, (x + (tile - preview.width) // 2, y + label), preview)
                    canvas = sheet
            output = BytesIO()
            if quality is None:
                canvas.save(output, format="PNG")
                mime_type = "image/png"
            else:
                flattened = Image.new("RGB", canvas.size, "white")
                flattened.paste(canvas, mask=canvas.getchannel("A") if canvas.mode == "RGBA" else None)
                flattened.save(output, format="JPEG", quality=quality)
                mime_type = "image/jpeg"
            return {"kind": "image", "images": results, "width": canvas.width, "height": canvas.height,
                    "mime_type": mime_type, "image_base64": b64encode(output.getvalue()).decode("ascii")}
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise PremiereError("image_analysis_failed", 422, "无法读取图片或生成预览，请检查文件格式和内容。") from error
