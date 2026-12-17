from service.workspace import require_workspace_project_id
from database.repositories import scene_layouts
from exceptions import PremiereError
from model.layout import EditScriptItemLayoutArgs, ReadScriptItemLayoutArgs, SaveSceneLayoutArgs


def read_script_item_layout(args: ReadScriptItemLayoutArgs) -> dict:
    host, project_id = scene_layouts.get_item_owner(args.script_item_id)
    require_workspace_project_id(project_id, project_type=host)
    result = scene_layouts.get_item_layout(host, project_id, args.script_item_id)
    return {**result, "script_item_id": args.script_item_id, "project_type": host, "project_id": project_id}


def edit_script_item_layout(args: EditScriptItemLayoutArgs) -> dict:
    current = read_script_item_layout(args)
    if current["revision"] != args.revision:
        raise PremiereError("scene_layout_conflict", 409, "画面布局已更新，请调用 read_script_item_layout 后重新编辑。")

    comp_id, sequence_id = args.comp_id, args.sequence_id
    if comp_id is not None or sequence_id is not None:
        canvas_project_id = require_workspace_project_id(project_type="ae" if comp_id is not None else "pr")
    elif scene := current["scene_layout"]:
        canvas_project_id = scene["project_id"]
        comp_id, sequence_id = scene["comp_id"], scene["sequence_id"]
    else:
        raise PremiereError("scene_canvas_required", 422, "首次创建布局请指定画布的 sequence_id 或 comp_id。")

    layout = SaveSceneLayoutArgs(revision=args.revision, canvas_project_id=canvas_project_id, comp_id=comp_id,
                                 sequence_id=sequence_id, layouts=args.layouts)
    updated = scene_layouts.save_item_layout(current["project_type"], current["project_id"], args.script_item_id,
                                             layout, workspace_scoped=True)
    return {**current, **updated}
