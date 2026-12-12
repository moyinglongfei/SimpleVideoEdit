from pathlib import Path, PureWindowsPath

FILE_EXTENSIONS = {
    "image": set(".avif .bmp .gif .heic .jpeg .jpg .png .psd .svg .tif .tiff .webp".split()),
    "audio": set(".aac .aif .aiff .flac .m4a .mp3 .ogg .opus .wav .wma".split()),
    "project": set(".aep .aepx .blend .drp .prproj".split()),
    "video": set(".avi .m2ts .m4v .mkv .mov .mp4 .mpeg .mpg .mxf .webm .wmv".split()),
    "subtitle": set(".ass .srt .ssa .vtt".split()),
}


def file_type(path: Path) -> str:
    """按扩展名识别权限规则中的文件类型。"""
    suffix = path.suffix.lower()
    return next((kind for kind, extensions in FILE_EXTENSIONS.items() if suffix in extensions), "other")


def asset_type(path: Path) -> str:
    """按扩展名识别素材类型，包括 Premiere 图形模板。"""
    return "graphic" if path.suffix.lower() in (".aegraphic", ".mogrt") else file_type(path)


def _valid_name(name: str) -> bool:
    """判断名称是否可用作 Windows 文件名或目录名。"""
    return (
        bool(name)
        and not name.endswith((".", " "))
        and not PureWindowsPath(name).is_reserved()
        and all(ord(char) >= 32 and char not in '<>:"/\\|?*' for char in name)
    )
