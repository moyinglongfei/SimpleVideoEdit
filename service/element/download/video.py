from pathlib import Path
from subprocess import DEVNULL, TimeoutExpired, run
from sys import executable
from urllib.parse import urlsplit

from .auth import AUTH_ERRORS, download_error, is_youtube_host
from .cookie import temporary_cookie_file
from .cookie.youtube import read_saved_cookies


def download_videos(url: str, directory: Path, cookies: Path | None = None) -> str | None:
    parsed = urlsplit(url)
    youtube = is_youtube_host(parsed.hostname)
    if youtube and parsed.scheme == "http":
        url = parsed._replace(scheme="https").geturl()
    error = _run_yt_dlp(url, directory, cookies)
    if cookies is None and error in AUTH_ERRORS and youtube:
        contents = read_saved_cookies()
        if contents:
            with temporary_cookie_file(contents) as saved:
                return _run_yt_dlp(url, directory, saved)
    return error


def _run_yt_dlp(url: str, directory: Path, cookies: Path | None) -> str | None:
    try:
        result = run(
            [executable, "-m", "yt_dlp", "--ignore-config", "--no-cache-dir", "--no-playlist", "--socket-timeout", "12",
             "--js-runtimes", "node", *(["--cookies", str(cookies)] if cookies else []),
             "--paths", str(directory), "--windows-filenames", "--merge-output-format", "mp4",
             "-f", "bv*+ba/b", "-o", "%(title).100s [%(id)s].%(ext)s", "--", url],
            capture_output=True, stdin=DEVNULL, timeout=90,
        )
    except TimeoutExpired:
        return "download_timeout"
    return download_error(result.stderr, "yt_dlp_failed") if result.returncode else None
