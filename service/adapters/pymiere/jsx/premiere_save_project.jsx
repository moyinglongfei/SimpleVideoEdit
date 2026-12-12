// JSX 主入口。核对工程 ID 和路径后保存工程。
ExtendJSON.stringify((function (args) {
    var project = app.isDocumentOpen() && app.project;
    if (!project || !project.path) {
        return {failure: "no_project"};
    }
    if (project.documentID !== args.project_id || project.path !== args.project_path) {
        return {failure: "project_mismatch"};
    }
    try {
        var saved = project.save();
        if (saved === 0 || saved === true) {
            return {project_id: args.project_id, project_path: args.project_path, saved: true};
        }
    } catch (error) {
        return {failure: "project_save_failed"};
    }
    return {failure: "project_save_failed"};
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__"))))
