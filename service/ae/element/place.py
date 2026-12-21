from pathlib import Path

from database.connection import DatabaseError
from database.repositories.project_timeline import find_analysis_element
from model.ae_element import FootageElementArgs, PlaceElementArgs, TextElementArgs
from model.layer import PlaceMaskArgs
from service.preference import placement_font

from ..layer.crud import _PROPERTY_WRITE_JSX, _run_layer_operation
from ..project.crud import _error


def place_element(args: PlaceElementArgs) -> dict:
    """将文件素材或 AE 原生元素放进指定合成，保存后同步素材和图层。"""
    values = args.model_dump(exclude={"project_id", "project_path", "comp_id", "script_item_id", "layout"}, exclude_none=True)
    if getattr(args.element, "fill_color", False) is None:
        values["element"]["fill_color"] = None
    if isinstance(args.element, TextElementArgs):
        font = placement_font(args.element.text, args.element.font)
        if font is not None:
            values["element"]["font"] = font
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
            path = path.resolve()
            if args.element.import_mode == "layered" and path.suffix.lower() != ".psd":
                raise _error("ae_layered_psd_required")
            values["element"]["media_path"] = str(path)
        except (OSError, ValueError, RuntimeError) as error:
            raise _error("ae_media_not_found") from error
        values["element"].pop("element_id", None)
    return _run_layer_operation("place_element", args, values, shared_script=_PROPERTY_WRITE_JSX)


def place_mask(args: PlaceMaskArgs) -> dict:
    """在已有图层上创建原生蒙版并同步工程。"""
    values = args.model_dump(exclude={"project_id", "project_path", "comp_id"}, exclude_none=True)
    return _run_layer_operation("place_mask", args, values, shared_script=_PROPERTY_WRITE_JSX)
