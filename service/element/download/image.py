from http.cookiejar import MozillaCookieJar
from pathlib import Path
from subprocess import DEVNULL, TimeoutExpired, run
from sys import executable
from urllib.parse import unquote, urlsplit

import httpx
from PIL import Image

from utils.file_names import file_type

from .auth import AUTH_ERRORS, download_error


def _download_direct(url: str, directory: Path, cookies: Path | None) -> tuple[bool, str | None]:
    try:
        jar = MozillaCookieJar(cookies)
        if cookies is not None:
            jar.load(ignore_discard=True)
        with httpx.Client(cookies=jar, follow_redirects=True, timeout=12) as client, client.stream("GET", url) as response:
            if response.status_code in {401, 403}:
                return False, "download_login_required" if response.status_code == 401 else "download_access_denied"
            content_type = response.headers.get("content-type", "").split(";")[0].casefold()
            if not response.is_success or not (
                content_type.startswith("image/") or file_type(Path(unquote(response.url.path))) == "image"
            ):
                return False, None
            provisional = directory / "direct.part"
            with provisional.open("wb") as output:
                for chunk in response.iter_bytes():
                    output.write(chunk)
        with Image.open(provisional) as image:
            extension = next((suffix for suffix, format_name in Image.registered_extensions().items()
                              if format_name == image.format and file_type(Path("image" + suffix)) == "image"), None)
            image.verify()
        if extension is not None:
            provisional.rename(directory / ("image" + extension))
            return True, None
    except (httpx.HTTPError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        pass
    return False, None


def download_images(url: str, directory: Path, cookies: Path | None = None) -> str | None:
    if file_type(Path(unquote(urlsplit(url).path))) == "video":
        return "video_file_link"
    try:
        result = run(
            [executable, "-m", "gallery_dl", "--config-ignore", "--cache-file", ":memory:", "--no-input",
             "--directory", str(directory), *(["--cookies", str(cookies)] if cookies else []), "--", url],
            capture_output=True, stdin=DEVNULL, timeout=90,
        )
    except TimeoutExpired:
        return "download_timeout"
    error = download_error(result.stdout + result.stderr, "gallery_dl_failed" if result.returncode else None)
    if error not in AUTH_ERRORS and not any(path.is_file() and file_type(path) == "image" for path in directory.rglob("*")):
        downloaded, direct_error = _download_direct(url, directory, cookies)
        if downloaded:
            return None
        return direct_error or error
    return error
