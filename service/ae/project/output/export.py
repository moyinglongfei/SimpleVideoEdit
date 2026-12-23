from os import name as os_name
from pathlib import Path
from tempfile import TemporaryDirectory

from database.connection import DatabaseError
from database.repositories import preferences as preference_repo
from exceptions import AfterEffectsError
from exceptions.ae_project import AE_PROJECT_FAILURES
from model.composition import AeExportCompositionArgs
from tools.runtime.operation_log import record_project_path
from utils.file_names import _valid_name

from ..crud import _call, _confirm_project, _error, _target_path
from .template import OUTPUT_TEMPLATES_AEP, inspect_seed_aep


def _sync_seed_templates(
    *,
    return_project_path: Path | None,
    target_format: str | None = None,
    output_extension: str | None = None,
    overwrite: bool = False,
) -> dict | None:
    """遍历种子 `.aep` 中的所有渲染队列格式，只注册本机 AE 真实支持的模板。"""
    if not OUTPUT_TEMPLATES_AEP.is_file():
        return None
    try:
        hints = inspect_seed_aep(OUTPUT_TEMPLATES_AEP)
    except (OSError, ValueError):
        hints = []
    try:
        return _call("register_output_template", {
            "seed_project_path": str(OUTPUT_TEMPLATES_AEP.resolve()),
            "seed_hints": hints,
            "target_format": target_format,
            "output_extension": output_extension,
            "return_project_path": str(return_project_path) if return_project_path else None,
            "overwrite": overwrite,
        }, timeout=60)
    except AfterEffectsError:
        return None


def _preferred_export_for_extension(extension: str) -> str | None:
    ext_key = extension.lstrip(".").lower()
    if not ext_key:
        return None
    try:
        pref = preference_repo.get_current_preference()
    except DatabaseError:
        return None
    formats = pref.get("ae_export_formats")
    if not isinstance(formats, dict):
        return None
    value = formats.get(ext_key) or formats.get(f".{ext_key}")
    return value.strip() if isinstance(value, str) and value.strip() else None


def ae_export_composition(args: AeExportCompositionArgs) -> dict:
    """用 AE 渲染队列导出合成；支持模板名、导出格式、偏好格式映射与种子模板自动校验注册。"""
    path = _target_path(args)
    if path is not None:
        record_project_path(path)
    output = Path(args.output_path)
    extension = output.suffix.lower()
    if not output.is_absolute() or not extension or not _valid_name(output.name) or not output.parent.is_dir():
        raise _error("ae_export_output_invalid")
    output = output.parent.resolve() / output.name
    if output.exists() or output.is_symlink():
        raise _error("ae_export_output_exists")

    resolved_template = args.output_template
    resolved_format = args.output_format
    if resolved_template is None and resolved_format is None:
        preferred = _preferred_export_for_extension(extension)
        if preferred is not None:
            resolved_format = preferred

    failed_attempts = []
    excluded_templates: list[str] = []
    excluded_formats: list[str] = []
    seed_synced = False
    explicit_template = resolved_template is not None
    explicit_format = resolved_format is not None
    max_attempts = 1 if explicit_template else (2 if explicit_format else 6)

    for attempt in range(max_attempts):
        try:
            with TemporaryDirectory(prefix="sve-ae-export-", dir=output.parent, ignore_cleanup_errors=True) as directory:
                staged = Path(directory) / f"render{extension}"
                result = _call("export_composition", {
                    "project_path": str(path) if path else None,
                    "comp_id": args.comp_id,
                    "output_path": str(staged),
                    "output_extension": extension,
                    "output_format": resolved_format,
                    "output_template": resolved_template,
                    "render_template": args.render_template,
                    "render_settings": args.render_settings,
                    "output_settings": args.output_settings,
                    "excluded_output_templates": excluded_templates,
                    "excluded_output_formats": excluded_formats,
                    "export_range": args.export_range,
                    "start_seconds": args.start_seconds,
                    "end_seconds": args.end_seconds,
                }, timeout=3600)
                actual = _confirm_project(result, path)
                if actual is not None:
                    record_project_path(actual)
                if (result.get("exported") is not True or type(result.get("comp_id")) is not int
                        or (args.comp_id is not None and result["comp_id"] != args.comp_id)
                        or not staged.is_file() or not staged.stat().st_size):
                    raise _error("ae_export_failed")
                size = staged.stat().st_size
                if os_name == "nt":
                    staged.rename(output)
                else:
                    output.hardlink_to(staged)
            effective_range = result.get("export_range") or (
                "custom" if (args.start_seconds is not None or args.end_seconds is not None) else args.export_range
            )
            return {**result, "project_id": args.project_id, "output_path": str(output), "size_bytes": size,
                    "export_range": effective_range, "failed_attempts": failed_attempts}
        except AfterEffectsError as error:
            # 显式格式（含偏好）在本机未找到现成模板 -> 遍历种子 .aep，仅在本机 AE 真实支持时注册并重试
            if error.code == "ae_export_template_invalid" and explicit_format and not seed_synced and attempt + 1 < max_attempts:
                seed_synced = True
                sync_res = _sync_seed_templates(return_project_path=path, target_format=resolved_format)
                if sync_res and sync_res.get("matched") and isinstance(sync_res.get("template_name"), str):
                    resolved_template = sync_res["template_name"]
                    resolved_format = None
                    continue
                if sync_res:
                    error.details["seed_supported_formats"] = sync_res.get("supported_formats") or []
                    if sync_res.get("unsupported_items"):
                        error.details["seed_unsupported_items"] = sync_res["unsupported_items"]

            # 自动模式：本机缺模板或全部候选试完前，先从种子扫描注册本机支持的同扩展名格式
            if error.code == "ae_export_template_invalid" and not explicit_template and not explicit_format:
                if not seed_synced and attempt + 1 < max_attempts:
                    seed_synced = True
                    sync_res = _sync_seed_templates(return_project_path=path, output_extension=extension)
                    registered = (sync_res or {}).get("registered_templates") or []
                    if any(not item.get("already_exists") for item in registered if isinstance(item, dict)):
                        continue
                if failed_attempts:
                    raise AfterEffectsError("ae_export_failed", *AE_PROJECT_FAILURES["ae_export_failed"],
                                            details={"attempts": failed_attempts}) from error

            failed_attempts.append({"code": error.code, "message": str(error), **error.details})
            template = error.details.get("output_template")
            fmt = error.details.get("output_format")
            progressed = False
            if (error.code == "ae_export_failed" and error.details.get("render_stage") == "render"
                    and not explicit_template and not explicit_format and attempt + 1 < max_attempts):
                if isinstance(template, str) and template not in excluded_templates:
                    excluded_templates.append(template)
                    progressed = True
                elif isinstance(fmt, str) and fmt not in excluded_formats:
                    excluded_formats.append(fmt)
                    progressed = True
                # 本机默认编码器渲染失败时，从种子扫描并注册该扩展名下本机真实支持的其它格式作为回退
                if progressed and not seed_synced:
                    seed_synced = True
                    _sync_seed_templates(return_project_path=path, output_extension=extension)
            if progressed:
                continue
            if len(failed_attempts) > 1:
                error.details["attempts"] = failed_attempts
            raise
        except FileExistsError as error:
            raise _error("ae_export_output_exists") from error
        except OSError as error:
            raise _error("ae_export_failed") from error
