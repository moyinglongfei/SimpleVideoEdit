ExtendJSON.stringify((function (args) {
    var destination = new File(args.project_path);
    if (!destination.exists) return {failure: "project_not_found"};

    function pathKey(file) {
        return File.fs === "Windows" ? file.fsName.toLowerCase() : file.fsName;
    }

    function matches(project) {
        return project && project.path && pathKey(new File(project.path)) === pathKey(destination);
    }

    var project = app.project;
    if (!matches(project)) {
        var open = app.projects;
        var existing = null;
        for (var i = 0; open && i < open.numProjects; i++) {
            if (matches(open[i])) {
                existing = open[i];
                break;
            }
        }
        if (existing) {
            if (args.project_id && existing.documentID !== args.project_id) return {failure: "project_mismatch"};
            try { app.project = existing; } catch (error) {}
            if (!matches(app.project)) {
                var sequence = existing.activeSequence || (existing.sequences.numSequences ? existing.sequences[0] : null);
                if (sequence) {
                    try { existing.openSequence(sequence.sequenceID); } catch (error) {}
                }
            }
        } else {
            try {
                if (!app.openDocument(destination.fsName) && !matches(app.project)) return {failure: "project_open_failed"};
            } catch (error) {
                return {failure: "project_open_failed"};
            }
        }
        project = app.project;
    }
    if (!matches(project)) return {failure: "project_activation_failed"};
    if (args.project_id && project.documentID !== args.project_id) return {failure: "project_mismatch"};
    return {project_id: project.documentID, project_path: project.path};
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__"))))
