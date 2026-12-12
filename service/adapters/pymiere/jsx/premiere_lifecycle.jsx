(function (args) {
// __SNAPSHOT_SCRIPT__
    function allProjects() {
        var output = [];
        for (var i = 0; i < app.projects.numProjects; i++) output.push(app.projects[i]);
        return output;
    }

    function pathKey(path) {
        var resolved = new File(path).fsName;
        return File.fs === "Windows" ? resolved.toLowerCase() : resolved;
    }

    function handle(project) {
        return {project_id: project.documentID, project_path: project.path, project_name: project.name};
    }

    function saved(project) {
        try {
            var result = project.save();
            return result === 0 || result === true;
        } catch (error) {
            return false;
        }
    }

    function recover(project, index) {
        var root = new Folder(args.recovery_root);
        if (!root.exists && !root.create()) return null;
        var name = "未命名工程-" + args.recovery_token + "-" + (index + 1);
        var directory = new Folder(root.fsName + "/" + name);
        if (directory.exists || !directory.create()) return null;
        var destination = new File(directory.fsName + "/" + name + ".prproj");
        var code;
        try { code = project.saveAs(destination.fsName); } catch (error) {}
        if (!destination.exists) {
            directory.remove();
            return null;
        }
        if (code !== 0 && code !== true) return null;
        var opened = allProjects(), destinationKey = pathKey(destination.fsName);
        for (var i = 0; i < opened.length; i++) {
            if (opened[i].documentID && opened[i].path && pathKey(opened[i].path) === destinationKey) return opened[i];
        }
        return null;
    }

    function snapshot(project) {
        try { return projectSnapshot(project); } catch (error) { return null; }
    }

    function outcome() {
        var open = allProjects();
        if (args.operation === "list_open") {
            var paths = {};
            for (var i = 0; i < open.length; i++) {
                if (open[i].path) paths[i] = open[i].path;
            }
            return {paths: paths};
        }
        if (args.operation === "close") {
            var target = null;
            for (var j = 0; j < open.length; j++) {
                var candidate = open[j];
                var sameId = candidate.documentID === args.project_id;
                var samePath = !!candidate.path && pathKey(candidate.path) === pathKey(args.project_path);
                if (sameId !== samePath) return {failure: "project_mismatch"};
                if (sameId) target = candidate;
            }
            if (!target) return {closed: true, already_closed: true};
            if (!saved(target)) return {failure: "project_save_failed", details: handle(target)};
            var beforeClose = snapshot(target);
            try { target.closeDocument(0, 0); } catch (error) {}
            var remaining = allProjects();
            for (var k = 0; k < remaining.length; k++) {
                if (remaining[k].documentID === args.project_id) return {failure: "project_close_failed"};
            }
            return {closed: true, saved: true, snapshot: beforeClose};
        }

        if (args.operation === "save_all") {
            var active = app.isDocumentOpen() && app.project;
            var activeId = active ? active.documentID : null;
            var records = {}, savedAs = {};
            for (var n = 0; n < open.length; n++) {
                if (open[n].path && (!open[n].documentID || !/\.prproj$/i.test(open[n].path))) {
                    return {failure: "invalid_project_path", details: handle(open[n])};
                }
            }
            for (var u = 0; u < open.length; u++) {
                var unsaved = open[u];
                if (!unsaved.path) {
                    var original = handle(unsaved);
                    var wasActive = active && (unsaved === active || (activeId && original.project_id === activeId));
                    var recovered = recover(unsaved, u);
                    if (!recovered) return {failure: "premiere_recovery_save_failed", details: original};
                    savedAs[pathKey(recovered.path)] = true;
                    if (wasActive) activeId = recovered.documentID;
                }
            }
            open = allProjects();
            for (var p = 0; p < open.length; p++) {
                var project = open[p];
                var record = handle(project);
                if (!record.project_id || !record.project_path) return {failure: "premiere_projects_changed"};
                if (savedAs[pathKey(record.project_path)]) {
                    record.saved_as = true;
                } else if (!saved(project)) {
                    return {failure: "project_save_failed", details: record};
                }
                record.snapshot = snapshot(project);
                records[p] = record;
            }
            return {saved_projects: records, active_project_id: activeId};
        }

        if (args.operation === "quit") {
            if (open.length !== args.project_count) return {failure: "premiere_projects_changed"};
            for (var q = 0; q < open.length; q++) {
                var path = args.expected_projects[open[q].documentID];
                if (!path || !open[q].path || pathKey(path) !== pathKey(open[q].path)) {
                    return {failure: "premiere_projects_changed"};
                }
            }
            // 工程入库期间仍可能有修改，退出前在同一次 JSX 里再保存。
            for (var v = 0; v < open.length; v++) {
                if (!saved(open[v])) return {failure: "project_save_failed", details: handle(open[v])};
            }
            try { app.quit(); } catch (error) { return {failure: "premiere_quit_failed"}; }
            return {quit_requested: true};
        }
        return {failure: "premiere_lifecycle_failed"};
    }
    return snapshotJSON(outcome());
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__")))
