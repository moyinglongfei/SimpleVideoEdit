from os import name as os_name
from pathlib import Path
from tempfile import TemporaryDirectory

from exceptions import PremiereError
from exceptions.premiere_tools import EXPORT_SEQUENCE_FAILURES
from model.pr_project import ExportSequenceArgs
from utils.file_names import _valid_name

from ..adapters.index import evaluate, get_workspace_project
from ..adapters.pymiere.premiere import EXPORT_SEQUENCE_SCRIPT


_EXPORT_RANGES = {"entire": 0, "in_to_out": 1, "work_area": 2}


def export_sequence(args: ExportSequenceArgs) -> dict:
    """用 Premiere 原生导出当前工作间工程中的指定序列。"""
    output = Path(args.output_path)
    if not output.is_absolute() or not output.suffix or not _valid_name(output.name) or not output.parent.is_dir():
        raise PremiereError("export_output_invalid", *EXPORT_SEQUENCE_FAILURES["export_output_invalid"])
    output = output.parent.resolve() / output.name
    if output.exists() or output.is_symlink():
        raise PremiereError("export_output_exists", *EXPORT_SEQUENCE_FAILURES["export_output_exists"])
    preset = Path(args.preset_path)
    if not preset.is_absolute() or preset.suffix.lower() != ".epr" or not preset.is_file():
        raise PremiereError("export_preset_invalid", *EXPORT_SEQUENCE_FAILURES["export_preset_invalid"])

    target = get_workspace_project(args.project_id)
    try:
        with TemporaryDirectory(prefix=".sve-export-", dir=output.parent, ignore_cleanup_errors=True) as directory:
            staged = Path(directory) / output.name
            result = evaluate(EXPORT_SEQUENCE_SCRIPT, {
                **target, "sequence_id": args.sequence_id, "output_path": str(staged),
                "preset_path": str(preset.resolve()), "work_area": _EXPORT_RANGES[args.export_range],
            }, "exported", EXPORT_SEQUENCE_FAILURES)
            sequence_id = result.get("sequence_id")
            if (result.get("exported") is not True or result.get("project_id") != target["project_id"]
                    or not isinstance(sequence_id, str) or (args.sequence_id is not None and sequence_id != args.sequence_id)
                    or not staged.is_file()
                    or staged.stat().st_size == 0):
                raise PremiereError("sequence_export_failed", *EXPORT_SEQUENCE_FAILURES["sequence_export_failed"])
            if any(path != staged for path in staged.parent.iterdir()):
                raise PremiereError("export_preset_multifile", *EXPORT_SEQUENCE_FAILURES["export_preset_multifile"])
            size = staged.stat().st_size
            if os_name == "nt":
                staged.rename(output)
            else:
                output.hardlink_to(staged)
    except FileExistsError as error:
        raise PremiereError("export_output_exists", *EXPORT_SEQUENCE_FAILURES["export_output_exists"]) from error
    except OSError as error:
        raise PremiereError("export_output_failed", *EXPORT_SEQUENCE_FAILURES["export_output_failed"]) from error
    return {**result, "output_path": str(output), "size_bytes": size, "export_range": args.export_range}
