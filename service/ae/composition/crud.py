from base64 import b64encode
from math import ceil
from os import name as os_name
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from database.repositories.workspaces import sync_host_timeline
from exceptions import AfterEffectsError
from exceptions.ae_project import AE_PROJECT_FAILURES
from model.composition import AeCaptureFrameArgs, AeExportCompositionArgs, CreateCompositionArgs, PlacePrecompositionArgs, PrecomposeLayersArgs, SwitchCompositionArgs
from model.workspace import HostTimeline
from tools.runtime.operation_log import record_project_path
from utils.frame_preview import compose_frames, read_exported_frame
from utils.file_names import _valid_name
from utils.time import exact_frame_rate

from ..layer.crud import _run_layer_operation
from ..project.crud import _call, _confirm_project, _error, _save_snapshot, _target_path, deferred_edit


def _composition_result(result: dict, path: Path | None, *, action: str | None = None) -> dict:
    snapshot, comp = result.pop("snapshot", None), result.pop("composition", None)
    if deferred_edit.get() and result.get("deferred") is True:
        _confirm_project(result, path)
        if not isinstance(comp, dict) or type(comp.get("comp_id")) is not int:
            raise AfterEffectsError("ae_result_invalid", 502, "After Effects 未确认合成编辑结果。")
        return {**result, **comp}
    if not isinstance(snapshot, dict) or not isinstance(comp, dict) or comp.get("comp_id") is None:
        raise AfterEffectsError("ae_result_invalid", 502, "After Effects 未返回完整的合成状态。")
    actual = _confirm_project(snapshot, path)
    if action is not None and (actual is None or type(result.get("saved")) is not bool):
        raise AfterEffectsError("ae_result_invalid", 502, "After Effects 未返回完整的工程保存状态。")
    if actual is not None:
        stored = _save_snapshot(snapshot, actual, action=action)
        result.update(project_id=stored["project_id"], edit_version=stored["edit_version"])
        if snapshot.get("active_comp_id") == comp["comp_id"]:
            sync_host_timeline("ae", HostTimeline(comp["comp_id"], comp["name"], str(actual)))
    return {**result, **comp, "project_path": str(actual) if actual else None,
            "active_comp_id": snapshot.get("active_comp_id")}


def create_composition(args: CreateCompositionArgs) -> dict:
    """创建并打开一个合成，保存工程并同步合成目录。"""
    path = _target_path(args)
    values = args.model_dump(exclude={"project_id", "project_path"})
    values["frame_rate"] = exact_frame_rate(args.frame_rate)
    result = _call("create_composition", {**values, "project_path": str(path) if path else None}, timeout=30)
    return _composition_result(result, path, action="create_composition")


def switch_composition(args: SwitchCompositionArgs) -> dict:
    """在 AE 中打开指定合成并同步活动合成信息。"""
    path = _target_path(args)
    result = _call("switch_composition", {"project_path": str(path) if path else None, "comp_id": args.comp_id})
    return _composition_result(result, path)


def place_precomposition(args: PlacePrecompositionArgs) -> dict:
    """把已有合成作为预合成图层放置，并同步引用关系。"""
    values = args.model_dump(exclude={"project_id", "project_path", "comp_id", "script_item_id", "layout"}, exclude_none=True)
    return _run_layer_operation("place_precomposition", args, values)


def precompose_layers(args: PrecomposeLayersArgs) -> dict:
    """把指定图层移入新合成，并在原合成留下引用层。"""
    return _run_layer_operation("precompose_layers", args, {"comp_name": args.comp_name, "layer_ids": args.layer_ids})


def ae_capture_frame(args: AeCaptureFrameArgs) -> dict:
    """抓取 AE 当前合成的原生渲染帧，多帧组合成一张时间标注图。"""
    path = _target_path(args)
    if path is not None:
        record_project_path(path)
    times = args.times_seconds if args.times_seconds is not None else [args.time_seconds]
    try:
        with TemporaryDirectory(prefix="simplevideoedit-ae-frame-") as directory:
            folders = [Path(directory) / str(index) for index in range(len(times))]
            for folder in folders:
                folder.mkdir()
            result = _call("capture_composition_frame", {
                "project_path": str(path) if path else None, "comp_id": args.comp_id,
                "resolution": args.resolution,
                "requests": [{"time_seconds": time, "output_stem": str(folder / "frame_[#####]")}
                             for folder, time in zip(folders, times, strict=True)],
            }, timeout=90 if len(times) > 1 else 45)
            actual = _confirm_project(result, path)
            if actual is not None:
                record_project_path(actual)
            frames = result.pop("frames")
            if not isinstance(frames, list) or len(frames) != len(times):
                raise ValueError("AE did not report all frames")
            factor = {"full": 1, "half": 2, "quarter": 4}[args.resolution]
            target_size = (ceil(result["composition_width"] / factor), ceil(result["composition_height"] / factor))
            paths = []
            for folder, frame in zip(folders, frames, strict=True):
                files = [file for file in folder.iterdir()
                         if file.is_file() and file.suffix.lower() in {".png", ".tif", ".tiff", ".psd", ".jpg", ".jpeg"}]
                if len(files) != 1:
                    raise ValueError("AE did not export exactly one image per frame")
                source = files[0]
                with Image.open(source) as image:
                    frame.update(render_width=image.width, render_height=image.height)
                    oversized = image.width > target_size[0] or image.height > target_size[1]
                    if oversized:
                        result["native_resolution_applied"] = False
                    if source.suffix.lower() == ".png" and not oversized:
                        paths.append(source)
                        continue
                    converted = folder / "preview.png"
                    with image.convert("RGBA") as preview:
                        if oversized:
                            preview.thumbnail(target_size, Image.Resampling.LANCZOS)
                        preview.save(converted, format="PNG")
                    paths.append(converted)
            if len(paths) == 1:
                png, width, height = read_exported_frame(paths[0])
                result.update(frames[0])
            else:
                png, width, height = compose_frames(paths, frames)
                result["frames"] = frames
    except (KeyError, OSError, TypeError, ValueError, Image.DecompressionBombError) as error:
        raise _error("ae_frame_export_failed") from error
    if args.project_id is not None:
        result["project_id"] = args.project_id
    return {
        **result, "width": width, "height": height, "mime_type": "image/png", "image_base64": b64encode(png).decode("ascii"),
    }


def ae_export_composition(args: AeExportCompositionArgs) -> dict:
    path = _target_path(args)
    if path is not None:
        record_project_path(path)
    output = Path(args.output_path)
    if not output.is_absolute() or output.suffix.lower() != ".mp4" or not _valid_name(output.name) or not output.parent.is_dir():
        raise _error("ae_export_output_invalid")
    output = output.parent.resolve() / output.name
    if output.exists() or output.is_symlink():
        raise _error("ae_export_output_exists")
    failed_attempts = []
    excluded_templates = []
    max_attempts = 1 if args.output_template is not None else 3
    for attempt in range(max_attempts):
        try:
            with TemporaryDirectory(prefix="sve-ae-export-", dir=output.parent, ignore_cleanup_errors=True) as directory:
                staged = Path(directory) / "render.mp4"
                result = _call("export_composition", {"project_path": str(path) if path else None, "comp_id": args.comp_id,
                               "output_path": str(staged), "output_template": args.output_template,
                               "render_template": args.render_template, "render_settings": args.render_settings,
                               "output_settings": args.output_settings,
                               "excluded_output_templates": excluded_templates, "export_range": args.export_range}, timeout=3600)
                actual = _confirm_project(result, path)
                if actual is not None:
                    record_project_path(actual)
                if (result.get("exported") is not True or type(result.get("comp_id")) is not int
                        or (args.comp_id is not None and result["comp_id"] != args.comp_id)
                        or not staged.is_file() or not staged.stat().st_size
                        or any(file != staged for file in staged.parent.iterdir())):
                    raise _error("ae_export_failed")
                size = staged.stat().st_size
                if os_name == "nt":
                    staged.rename(output)
                else:
                    output.hardlink_to(staged)
            return {**result, "project_id": args.project_id, "output_path": str(output), "size_bytes": size,
                    "export_range": args.export_range, "failed_attempts": failed_attempts}
        except AfterEffectsError as error:
            if error.code == "ae_export_template_invalid" and failed_attempts:
                raise AfterEffectsError("ae_export_failed", *AE_PROJECT_FAILURES["ae_export_failed"],
                                        details={"attempts": failed_attempts}) from error
            failed_attempts.append({"code": error.code, "message": str(error), **error.details})
            template = error.details.get("output_template")
            if (error.code == "ae_export_failed" and error.details.get("render_stage") == "render"
                    and isinstance(template, str) and template not in excluded_templates and attempt + 1 < max_attempts):
                excluded_templates.append(template)
                continue
            if len(failed_attempts) > 1:
                error.details["attempts"] = failed_attempts
            raise
        except FileExistsError as error:
            raise _error("ae_export_output_exists") from error
        except OSError as error:
            raise _error("ae_export_failed") from error
