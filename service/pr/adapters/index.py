import gzip
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Literal
from xml.etree.ElementTree import ParseError, iterparse
from zlib import error as DecompressionError

from exceptions import PremiereError
from model.pr_element import ElementTargetArgs

from .pymiere import connection, elements
from .pymiere.connection import run_observation
from .premiere import prepare_placement as prepare_native_placement

UXP_MIN_VERSION = (25, 6)
_selected_backend: ContextVar[Literal["pymiere"] | None] = ContextVar("premiere_backend", default=None)


def _read_project_version(path: Path) -> str:
    """从磁盘工程文件读取 Premiere 的保存版本。"""
    if path.suffix.lower() != ".prproj":
        raise PremiereError("invalid_project_version", 422, "请指定 Premiere Pro 的 .prproj 工程文件。")

    created = ""
    try:
        with path.open("rb") as project:
            is_compressed = project.read(2) == b"\x1f\x8b"
            project.seek(0)
            source = gzip.GzipFile(fileobj=project) if is_compressed else project
            with source:
                for _, element in iterparse(source, events=("end",)):
                    if element.tag == "MZ.BuildVersion.Modified" and element.text:
                        return element.text.strip()
                    if element.tag == "MZ.BuildVersion.Created" and element.text:
                        created = element.text.strip()
                    element.clear()
    except (OSError, EOFError, ParseError, DecompressionError) as error:
        raise PremiereError("invalid_project_version", 422, "无法读取 Premiere Pro 工程版本。") from error
    return created


def select_backend(
    project_path: str | Path | None = None, *, timeout: tuple[float, float] | None = None,
) -> Literal["pymiere", "uxp"]:
    """按磁盘工程或当前 Premiere 的版本选择后端。"""
    script = "ExtendJSON.stringify(app.version);"
    if project_path is not None:
        version = _read_project_version(Path(project_path))
    elif timeout is not None:
        version = run_observation(script, timeout)
    else:
        version = connection.run_script(script)
    match = re.match(r"^(\d+)\.(\d+)", version) if isinstance(version, str) else None
    if match is None:
        status = 422 if project_path is not None else 502
        raise PremiereError("invalid_project_version", status, "无法识别 Premiere Pro 版本。")
    major, minor = map(int, match.groups())
    return "uxp" if (major, minor) >= UXP_MIN_VERSION else "pymiere"


def _require_pymiere(timeout: tuple[float, float] | None = None) -> Literal["pymiere"]:
    if _selected_backend.get() is None and select_backend(timeout=timeout) == "uxp":
        raise PremiereError("uxp_not_implemented", 501, "当前 Premiere Pro 版本分配给 UXP，桥接尚未实现。")
    return "pymiere"


@contextmanager
def backend_scope(
    *, timeout: tuple[float, float] | None = None, selected: Literal["pymiere"] | None = None,
) -> Iterator[None]:
    """在一次工具操作内复用后端选择。"""
    token = _selected_backend.set(selected or _require_pymiere(timeout))
    try:
        yield
    finally:
        _selected_backend.reset(token)


def execute_element(operation: str, payload: dict, result_key: str) -> dict:
    _require_pymiere()
    return elements.execute_element(operation, payload, result_key)


def element_target(
    args: ElementTargetArgs, clip_id: str | None = None, *, track_type: str = "video", allow_internal: bool = False,
) -> dict:
    _require_pymiere()
    return elements.element_target(args, clip_id, track_type=track_type, allow_internal=allow_internal)


def evaluate(
    script: str, arguments: dict, result_key: str, failures: dict[str, tuple[int, str]], *, revision: bool = False,
    timeout: tuple[float, float] | None = None,
) -> dict:
    _require_pymiere(timeout)
    return connection.evaluate(script, arguments, result_key, failures, revision=revision, timeout=timeout)


def get_active_project(project_id: str | None = None, *, timeout: tuple[float, float] | None = None) -> dict[str, str]:
    _require_pymiere(timeout)
    return connection.get_active_project(project_id, timeout=timeout)


def get_workspace_project(project_id: str | None) -> dict[str, str]:
    if project_id is not None:
        _require_pymiere()
    return connection.get_workspace_project(project_id)
