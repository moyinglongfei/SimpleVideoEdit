"""导入已有的 Premiere / After Effects 工程到 projects/ 并全量同步至数据库与 element 表。"""

from __future__ import annotations

import hashlib
import json
import shutil
from contextlib import suppress
from dataclasses import asdict
from os.path import normcase
from pathlib import Path
from typing import Any

from database.connection import read_connection, write_connection
from exceptions import PremiereError
from exceptions.premiere_tools import SAVE_PROJECT_FAILURES
from model.ae_project import AeReadProjectArgs, ProjectFileArgs
from model.workspace import ImportProjectArgs, ProjectType
from tools.runtime.operation_log import record_project_path
from utils.file_names import _valid_name

from .crud import bind_current_workspace_project


PROJECTS_DIR = Path(__file__).resolve().parents[2] / "projects"
_SUPPORTED_EXTENSIONS: dict[str, ProjectType] = {
    ".prproj": "pr",
    ".aep": "ae",
}


def detect_project_type(project_path: str | Path) -> ProjectType:
    """根据工程文件后缀自动识别工程类型（pr / ae）。"""
    suffix = Path(project_path).suffix.lower()
    project_type = _SUPPORTED_EXTENSIONS.get(suffix)
    if project_type is None:
        raise PremiereError("unsupported_project_type", 422, "仅支持导入 .prproj 或 .aep 工程文件。")
    return project_type


def _validate_source_project(raw_path: str) -> tuple[Path, ProjectType]:
    path = Path(raw_path)
    if not path.is_absolute():
        raise PremiereError("invalid_project_path", 422, "请提供已有工程文件的绝对路径。")
    project_type = detect_project_type(path)
    try:
        if path.is_symlink():
            raise PremiereError("invalid_project_path", 422, "不支持导入符号链接工程文件。")
        resolved = path.resolve()
    except (OSError, ValueError, RuntimeError) as error:
        raise PremiereError("invalid_project_path", 422, "无法解析指定的工程文件路径。") from error
    if not resolved.is_file():
        raise PremiereError("project_not_found", 404, "找不到指定的工程文件。")
    return resolved, project_type


def _prepare_project_copy(source: Path, project_name: str | None) -> tuple[Path, Path, bool, bool]:
    """在 projects/<name>/ 下准备目标目录并复制工程文件。

    返回 (dest_dir, dest_path, copied_project, created_dir)。
    """
    name = project_name if project_name is not None else source.stem
    if not _valid_name(name):
        raise PremiereError("invalid_project_name", 422, "工程名称包含非法字符。")

    PROJECTS_DIR.mkdir(exist_ok=True)
    dest_dir = (PROJECTS_DIR / name).resolve()
    if dest_dir.parent != PROJECTS_DIR.resolve():
        raise PremiereError("invalid_project_name", 422, "目标工程目录必须位于 projects/ 下。")
    dest_path = dest_dir / f"{name}{source.suffix.lower()}"

    if dest_path.exists():
        if normcase(str(dest_path.resolve())) == normcase(str(source)):
            return dest_dir, dest_path, False, False
        raise PremiereError("project_exists", 409, f"目标工程已存在：{dest_path}")

    created_dir = not dest_dir.exists()
    try:
        dest_dir.mkdir(parents=False, exist_ok=True)
        shutil.copy2(source, dest_path)
    except OSError as error:
        if created_dir:
            with suppress(OSError):
                dest_dir.rmdir()
        raise PremiereError("project_copy_failed", 500, "复制工程文件到 projects 目录失败。") from error
    return dest_dir, dest_path, True, created_dir


def _copy_media_files(raw_paths: list[str], media_dir: Path) -> tuple[dict[str, str], int]:
    """将工程引用的本地存在素材复制到 media_dir，返回原路径到新路径的映射表和复制数量。"""
    unique_resolved: dict[str, tuple[Path, list[str]]] = {}
    for raw in raw_paths:
        if not raw:
            continue
        try:
            src = Path(raw).resolve()
        except (OSError, ValueError, RuntimeError):
            continue
        if not src.is_file():
            continue
        key = normcase(str(src))
        entry = unique_resolved.get(key)
        if entry is None:
            unique_resolved[key] = (src, [raw])
        elif raw not in entry[1]:
            entry[1].append(raw)

    if not unique_resolved:
        return {}, 0

    media_dir.mkdir(parents=True, exist_ok=True)
    media_root_key = normcase(str(media_dir.resolve()))
    used_names: dict[str, str] = {}
    path_map: dict[str, str] = {}
    copied_count = 0

    for src_key, (src, raw_aliases) in unique_resolved.items():
        if normcase(str(src.parent)) == media_root_key:
            continue
        candidate = media_dir / src.name
        cand_key = normcase(str(candidate))
        if cand_key in used_names or (candidate.exists() and normcase(str(candidate.resolve())) != src_key):
            digest = hashlib.sha1(src_key.encode("utf-8")).hexdigest()[:6]
            candidate = media_dir / f"{src.stem}_{digest}{src.suffix}"
            cand_key = normcase(str(candidate))
        used_names[cand_key] = src_key
        shutil.copy2(src, candidate)
        copied_count += 1
        dst_str = str(candidate.resolve())
        path_map[str(src)] = dst_str
        for alias in raw_aliases:
            path_map[alias] = dst_str

    return path_map, copied_count


def _probe_media_dimensions(path: Path, kind: str) -> tuple[int | None, int | None]:
    if not path.is_file():
        return None, None
    if kind == "image":
        try:
            from PIL import Image

            with Image.open(path) as image:
                return int(image.width), int(image.height)
        except Exception:
            return None, None
    if kind == "video":
        try:
            import cv2

            cap = cv2.VideoCapture(str(path))
            try:
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                return (width, height) if width > 0 and height > 0 else (None, None)
            finally:
                cap.release()
        except Exception:
            return None, None
    return None, None


def _snapshot_existing_element_keys() -> set[str]:
    with read_connection() as connection:
        return {
            row["path_key"]
            for row in connection.execute("SELECT path_key FROM element WHERE path_key IS NOT NULL")
        }


def _enrich_and_summarize_elements(
    project_id: str,
    project_type: ProjectType,
    existing_keys_before: set[str],
) -> dict[str, Any]:
    """补全本次导入工程关联素材的 source/尺寸/大小，并统计新入库、复用与脱机情况。"""
    query = (
        """
        SELECT * FROM element AS e
        WHERE EXISTS (SELECT 1 FROM json_each(e.pr_project_bins_json) AS p WHERE p.key=?)
        ORDER BY e.path, e.element_id
        """
        if project_type == "pr"
        else """
        SELECT * FROM element AS e
        WHERE e.path IS NOT NULL AND EXISTS (SELECT 1 FROM json_each(e.ae_projects) WHERE key=?)
        ORDER BY e.path, e.element_id
        """
    )
    imported_count = 0
    reused_count = 0
    missing_media_paths: list[str] = []
    elements_summary: list[dict[str, Any]] = []

    with write_connection(f"project:{project_type}:{project_id}") as connection:
        rows = connection.execute(query, (project_id,)).fetchall()
        for row in rows:
            raw_path = row["path"]
            path_key = row["path_key"]
            kind = row["kind"]
            size_bytes = row["source_size_bytes"]
            width = row["source_width"]
            height = row["source_height"]
            source = row["source"]
            changed = False

            if path_key is not None:
                if path_key in existing_keys_before:
                    reused_count += 1
                else:
                    imported_count += 1

            exists = False
            if isinstance(raw_path, str) and raw_path:
                file_path = Path(raw_path)
                exists = file_path.is_file()
                if not exists:
                    missing_media_paths.append(raw_path)
                else:
                    if size_bytes is None:
                        with suppress(OSError):
                            size_bytes = file_path.stat().st_size
                            changed = True
                    if width is None or height is None:
                        probed_w, probed_h = _probe_media_dimensions(file_path, kind)
                        if probed_w is not None and probed_h is not None:
                            width, height = probed_w, probed_h
                            changed = True

            if source is None and raw_path is not None:
                source = "project_import"
                changed = True

            if changed:
                connection.execute(
                    """
                    UPDATE element
                    SET source=?, source_size_bytes=?, source_width=?, source_height=?
                    WHERE element_id=?
                    """,
                    (source, size_bytes, width, height, row["element_id"]),
                )

            elements_summary.append({
                "element_id": row["element_id"],
                "path": raw_path,
                "kind": kind,
                "source_size_bytes": size_bytes,
                "source_width": width,
                "source_height": height,
                "missing": bool(raw_path and not exists),
            })

    return {
        "total_elements_count": len(elements_summary),
        "imported_elements_count": imported_count,
        "reused_elements_count": reused_count,
        "missing_media_paths": missing_media_paths,
        "elements": elements_summary,
    }


def _collect_pr_media_paths(snapshot: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    for item in snapshot.get("media_items", {}).values():
        path = item.get("source_path")
        if isinstance(path, str) and path:
            paths.append(path)
    for sequence in snapshot.get("sequences", {}).values():
        for elem in sequence.get("elements", {}).values():
            path = elem.get("source_path")
            if isinstance(path, str) and path:
                paths.append(path)
    return list(dict.fromkeys(paths))


def _import_pr_project(
    dest_dir: Path,
    dest_path: Path,
    *,
    copy_media: bool,
    existing_keys: set[str],
) -> dict[str, Any]:
    from service.pr.adapters.index import backend_scope, evaluate as pr_evaluate
    from service.pr.adapters.pymiere.premiere import RELINK_MEDIA_SCRIPT
    from service.pr.project.crud import pr_activate_project, read_snapshot
    from service.pr.project.repository import sync_project

    copied_media_count = 0
    relinked: list[dict[str, Any]] = []
    relink_failed: list[dict[str, Any]] = []

    with backend_scope():
        target = pr_activate_project(dest_path)
        current = read_snapshot(target, include_clip_sources=True)
        snapshot = current["snapshot"]

        if copy_media:
            raw_paths = _collect_pr_media_paths(snapshot)
            path_map, copied_media_count = _copy_media_files(raw_paths, dest_dir / "media")
            if path_map:
                relink_res = pr_evaluate(
                    RELINK_MEDIA_SCRIPT,
                    {"project_id": target["project_id"], "path_map": path_map},
                    "relinked",
                    SAVE_PROJECT_FAILURES,
                    timeout=(1, 60),
                )
                relinked = relink_res.get("relinked") or []
                relink_failed = relink_res.get("failed") or []
                current = read_snapshot(target, include_clip_sources=True)
                snapshot = current["snapshot"]

        edit_version = sync_project(snapshot, action="import_project", saved=True)

    project_id = snapshot["project_id"]
    element_summary = _enrich_and_summarize_elements(project_id, "pr", existing_keys)
    sequences = snapshot.get("sequences", {})
    clip_count = sum(
        len(elem.get("segments", {}))
        for seq in sequences.values()
        for elem in seq.get("elements", {}).values()
    )
    return {
        "project_type": "pr",
        "project_id": project_id,
        "project_name": dest_path.stem,
        "project_path": str(dest_path),
        "edit_version": edit_version,
        "sequence_count": len(sequences),
        "bin_count": len(snapshot.get("bins", {})),
        "clip_count": clip_count,
        "copied_media_count": copied_media_count,
        "relinked_media_count": len(relinked),
        "relink_skipped": [],
        "relink_failed": relink_failed,
        **element_summary,
    }


def _import_ae_project(
    dest_dir: Path,
    dest_path: Path,
    *,
    copy_media: bool,
    existing_keys: set[str],
) -> dict[str, Any]:
    from service.ae.project.crud import _call as ae_call, ae_open_project, ae_read_project

    copied_media_count = 0
    relinked: list[dict[str, Any]] = []
    relink_skipped: list[dict[str, Any]] = []
    relink_failed: list[dict[str, Any]] = []

    opened = ae_open_project(ProjectFileArgs(project_path=str(dest_path)))

    if copy_media:
        raw_paths = list(opened.get("media_paths") or [])
        path_map, copied_media_count = _copy_media_files(raw_paths, dest_dir / "media")
        if path_map:
            relink_res = ae_call(
                "relink_media",
                {"project_path": str(dest_path), "path_map": path_map},
                timeout=60,
            )
            relinked = relink_res.get("relinked") or []
            relink_skipped = relink_res.get("skipped") or []
            relink_failed = relink_res.get("failed") or []

    # 全量扫描所有合成与图层，确保数据库与 element 关联完整
    all_comp_ids = [
        comp["comp_id"]
        for comp in opened.get("compositions", [])
        if isinstance(comp.get("comp_id"), int)
    ]
    synced = ae_read_project(AeReadProjectArgs(project_path=str(dest_path)), comp_ids=all_comp_ids)
    project_id = synced["project_id"]
    element_summary = _enrich_and_summarize_elements(project_id, "ae", existing_keys)
    compositions = synced.get("compositions", [])
    layer_count = sum(len(comp.get("layers", [])) for comp in compositions)
    return {
        "project_type": "ae",
        "project_id": project_id,
        "project_name": dest_path.stem,
        "project_path": str(dest_path),
        "edit_version": synced["edit_version"],
        "composition_count": len(compositions),
        "folder_count": len(synced.get("folders", [])),
        "layer_count": layer_count,
        "copied_media_count": copied_media_count,
        "relinked_media_count": len(relinked),
        "relink_skipped": relink_skipped,
        "relink_failed": relink_failed,
        **element_summary,
    }


def import_project(args: ImportProjectArgs) -> dict[str, Any]:
    """导入已有 `.prproj` / `.aep` 工程到 `projects/<name>/`，打开同步全部内容并登记全部素材至 `element` 表。"""
    source_path, project_type = _validate_source_project(args.project_path)
    dest_dir, dest_path, copied_project, created_dir = _prepare_project_copy(source_path, args.project_name)
    record_project_path(dest_path)
    existing_keys = _snapshot_existing_element_keys()

    try:
        if project_type == "pr":
            result = _import_pr_project(dest_dir, dest_path, copy_media=args.copy_media, existing_keys=existing_keys)
        else:
            result = _import_ae_project(dest_dir, dest_path, copy_media=args.copy_media, existing_keys=existing_keys)
    except Exception:
        if copied_project:
            with suppress(OSError):
                if dest_path.exists():
                    dest_path.unlink()
            if created_dir:
                with suppress(OSError):
                    shutil.rmtree(dest_dir, ignore_errors=True)
        raise

    result["source_project_path"] = str(source_path)
    result["copied_project"] = copied_project
    result["copy_media"] = args.copy_media
    result["workspace_switched"] = False
    if args.switch_workspace:
        result["workspace"] = asdict(bind_current_workspace_project(result["project_id"], project_type=project_type))
        result["workspace_switched"] = True
    return result
