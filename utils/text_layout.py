from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from math import cos, radians, sin
from os import environ
from pathlib import Path
from sys import platform
from unicodedata import category

from fontTools.ttLib import TTCollection, TTFont, TTLibError
from PIL import ImageFont

from exceptions import PremiereError


def _font_key(name: str) -> str:
    return "".join(char for char in name.casefold() if not char.isspace() and char not in "-_")


@dataclass(frozen=True)
class _FontFace:
    path: Path
    index: int
    postscript: str
    names: frozenset[str]
    families: frozenset[str]
    regular: bool

    def covers(self, codepoints: set[int]) -> bool:
        try:
            with TTFont(self.path, fontNumber=self.index, lazy=True) as font:
                return codepoints <= (font.getBestCmap() or {}).keys()
        except (OSError, TTLibError, KeyError, ValueError):
            return False


def _describe_face(font: TTFont, path: Path, index: int) -> _FontFace | None:
    names = font["name"]
    postscript = names.getDebugName(6)
    if not postscript:
        return None
    direct, families = set(), set()
    for entry in names.names:
        if entry.nameID not in {1, 4, 6, 16}:
            continue
        try:
            value = _font_key(entry.toUnicode())
        except UnicodeError:
            continue
        (families if entry.nameID in {1, 16} else direct).add(value)
    style = (names.getBestSubFamilyName() or "").casefold()
    return _FontFace(path, index, postscript, frozenset(direct), frozenset(families),
                     style in {"regular", "normal", "book", "roman"})


@lru_cache(maxsize=1024)
def _font_faces(path: Path, modified_ns: int) -> tuple[_FontFace, ...]:
    try:
        if path.suffix.casefold() in {".ttc", ".otc"}:
            with TTCollection(path, lazy=True) as collection:
                faces = (_describe_face(font, path, index) for index, font in enumerate(collection.fonts))
                return tuple(face for face in faces if face is not None)
        with TTFont(path, lazy=True) as font:
            face = _describe_face(font, path, 0)
            return (face,) if face is not None else ()
    except (OSError, TTLibError, KeyError, ValueError):
        return ()


def _installed_faces() -> Iterator[_FontFace]:
    if platform == "win32":
        roots = [Path(environ.get("WINDIR", r"C:\Windows")) / "Fonts"]
        if local_appdata := environ.get("LOCALAPPDATA"):
            roots.append(Path(local_appdata) / "Microsoft" / "Windows" / "Fonts")
    elif platform == "darwin":
        roots = [Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library" / "Fonts"]
    else:
        roots = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".local" / "share" / "fonts"]
    for root in roots:
        for path in sorted(root.rglob("*")):
            if path.suffix.casefold() in {".ttf", ".otf", ".ttc", ".otc"}:
                try:
                    yield from _font_faces(path, path.stat().st_mtime_ns)
                except OSError:
                    continue


def _choose_font(text: str, font_family: str | None) -> _FontFace:
    codepoints = {ord(char) for char in text if not char.isspace() and category(char) not in {"Cc", "Cf"}}
    faces = list(_installed_faces())
    if font_family:
        key = _font_key(font_family)
        candidates = [face for face in faces if key in face.names or key in face.families]
        if not candidates:
            raise PremiereError("text_fit_font_unavailable", 422, f"找不到用于测量的已安装字体「{font_family}」。")
        candidates.sort(key=lambda face: (key != _font_key(face.postscript), key not in face.names, not face.regular))
    else:
        defaults = ("arialmt", "microsoftyahei", "pingfangscregular", "notosanscjkscregular", "dejavusans")
        ranks = {name: index for index, name in enumerate(defaults)}
        candidates = sorted(faces, key=lambda face: (ranks.get(_font_key(face.postscript), len(ranks)), not face.regular))
    for face in candidates:
        if face.covers(codepoints):
            return face
    raise PremiereError("text_fit_glyphs_unavailable", 422, "找不到能显示这段文字的单一字体，请指定覆盖对应字形的已安装字体。")


def fit_text(
    text: str, font_family: str | None, max_width: float, max_height: float,
    *, scale_percent: float, rotation_degrees: float,
) -> tuple[str, int, tuple[float, float, float, float]]:
    """返回适合画面宽高的字体、字号和相对于文字起点的像素边界。"""
    face = _choose_font(text, font_family)
    lines = text.splitlines()
    angle = radians(rotation_degrees)
    scale = scale_percent / 100
    horizontal, vertical = cos(angle) * scale, sin(angle) * scale

    def measure(size: int) -> tuple[float, float, float, float]:
        font = ImageFont.truetype(face.path, size=size, index=face.index)
        line_height = sum(font.getmetrics())
        bounds = []
        for index, line in enumerate(lines):
            left, top, right, bottom = font.getbbox(line, anchor="ls")
            baseline = index * line_height
            bounds.append((left, top + baseline, right, bottom + baseline))
        left = min(bound[0] for bound in bounds)
        top = min(bound[1] for bound in bounds)
        right = max(bound[2] for bound in bounds)
        bottom = max(bound[3] for bound in bounds)
        corners = [(x * horizontal - y * vertical, x * vertical + y * horizontal)
                   for x in (left, right) for y in (top, bottom)]
        xs, ys = zip(*corners)
        return min(xs), min(ys), max(xs), max(ys)

    low, high = 1, 8192
    best, fits = 0, (0.0, 0.0, 0.0, 0.0)
    try:
        while low <= high:
            size = (low + high) // 2
            left, top, right, bottom = measure(size)
            if right - left <= max_width and bottom - top <= max_height:
                best, fits = size, (left, top, right, bottom)
                low = size + 1
            else:
                high = size - 1
    except (OSError, ValueError) as error:
        raise PremiereError("text_fit_measurement_failed", 422, "无法测量所选字体和文字。") from error
    if best == 0 or fits[2] <= fits[0] or fits[3] <= fits[1]:
        raise PremiereError("text_fit_box_too_small", 422, "指定区域无法容纳这段文字，请扩大区域。")
    return face.postscript, best, fits
