import json
from pathlib import Path

from database.repositories.project_catalog import registered_project_path
from database.repositories.project_timeline import save_registered_element
from exceptions import PremiereError
from model.pr_element import RegisterElementArgs
from tools.runtime.operation_log import record_project_path


def register_element(args: RegisterElementArgs) -> dict:
    """登记已找到的素材，同时记录来源和分析。"""
    from service.workspace import require_workspace_project_id

    project_id = require_workspace_project_id(args.project_id)
    record_project_path(registered_project_path(project_id))
    path = None
    if args.path is not None:
        try:
            path = Path(args.path)
            if not path.is_absolute():
                raise ValueError("素材必须使用绝对路径")
            path = path.resolve()
            exists = path.is_file()
        except (OSError, ValueError, RuntimeError):
            raise PremiereError("invalid_media_path", 422, "请输入可用的本地素材绝对路径。") from None
        if not exists:
            raise PremiereError("media_file_not_found", 404, "找不到指定的素材文件。")

    data = args.model_dump(exclude={"project_id", "path", "element_id", "analysis_data"}, exclude_none=True)
    data["analysis_data_json"] = encode_analysis_data(args.analysis_data)
    return save_registered_element(project_id, path=path, element_id=args.element_id, data=data)


def encode_analysis_data(data: dict | None) -> str | None:
    if data is None:
        return None
    try:
        return json.dumps(data, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        raise PremiereError("invalid_analysis_data", 422, "结构化分析数据必须是合法的 JSON。") from None
