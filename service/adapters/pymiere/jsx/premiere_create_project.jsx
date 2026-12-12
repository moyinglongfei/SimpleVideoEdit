// JSX 主入口。校验输出路径，创建并核对激活的工程。
ExtendJSON.stringify((function (args) {
    var destination = new File(args.project_path);
    if (destination.fsName !== args.project_path) {
        return { failure: "project_create_failed" };
    }
    if (destination.exists || new Folder(args.project_path).exists) {
        return { failure: "project_exists" };
    }
    if (!app.newProject(destination.fsName)) {
        return { failure: "project_create_failed" };
    }

    var project = app.project;
    if (!project || new File(project.path).fsName !== destination.fsName) {
        return { failure: "project_create_failed" };
    }

    return {
        project_path: project.path,
        project_id: project.documentID,
        project_name: project.name
    };
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__"))))
