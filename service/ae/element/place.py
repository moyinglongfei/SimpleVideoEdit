from pathlib import Path

from database.connection import DatabaseError
from database.repositories.project_timeline import find_analysis_element
from model.ae_element import FootageElementArgs, PlaceElementArgs

from ..layer.crud import _run_layer_operation
from ..project.crud import _error


def place_element(args: PlaceElementArgs) -> dict:
    """将文件素材或 AE 原生元素放进指定合成，保存后同步素材和图层。"""
    values = args.model_dump(exclude={"project_id", "project_path", "comp_id"}, exclude_none=True)
    if isinstance(args.element, FootageElementArgs):
        media_path = args.element.media_path
        if args.element.element_id is not None:
            try:
                existing = find_analysis_element(path=None, element_id=args.element.element_id)
            except DatabaseError as error:
                raise _error("ae_project_catalog_unavailable") from error
            media_path = existing["path"] if existing else None
        try:
            path = Path(media_path) if media_path else None
            if path is None or not path.is_absolute() or not path.is_file():
                raise _error("ae_media_not_found")
            values["element"]["media_path"] = str(path.resolve())
        except (OSError, ValueError, RuntimeError) as error:
            raise _error("ae_media_not_found") from error
        values["element"].pop("element_id", None)
    return _run_layer_operation("place_element", args, values)
