ExtendJSON.stringify((function (args) {
    var project = app.project;
    if (!project || !project.path) return {failure: "no_project"};
    if (args.project_id && project.documentID !== args.project_id) return {failure: "project_mismatch"};

    var mapping = args.path_map || {};
    var normalized = {};
    for (var key in mapping) {
        if (!mapping.hasOwnProperty(key)) continue;
        var normKey = File.fs === "Windows" ? String(key).toLowerCase() : String(key);
        normalized[normKey] = String(mapping[key]);
    }

    var relinked = [];
    var failed = [];

    function walk(parent) {
        for (var i = 0; i < parent.children.numItems; i++) {
            var item = parent.children[i];
            if (item.type === ProjectItemType.BIN) {
                walk(item);
            } else if (!item.isSequence()) {
                var oldPath = "";
                try { oldPath = String(item.getMediaPath() || ""); } catch (error) { oldPath = ""; }
                if (!oldPath) continue;
                var lookup = File.fs === "Windows" ? oldPath.toLowerCase() : oldPath;
                if (!normalized.hasOwnProperty(lookup)) continue;
                var newPath = normalized[lookup];
                try {
                    if (item.canChangeMediaPath && !item.canChangeMediaPath()) {
                        failed.push({node_id: item.nodeId, old_path: oldPath, new_path: newPath, reason: "cannot_change_media_path"});
                        continue;
                    }
                    var ok = item.changeMediaPath(newPath, true);
                    if (ok === false) {
                        failed.push({node_id: item.nodeId, old_path: oldPath, new_path: newPath, reason: "change_media_path_false"});
                    } else {
                        relinked.push({node_id: item.nodeId, old_path: oldPath, new_path: newPath});
                    }
                } catch (error) {
                    failed.push({node_id: item.nodeId, old_path: oldPath, new_path: newPath, reason: String(error.message || error)});
                }
            }
        }
    }

    walk(project.rootItem);
    if (relinked.length > 0) {
        try { project.save(); } catch (error) { return {failure: "project_save_failed"}; }
    }
    return {
        project_id: project.documentID,
        project_path: project.path,
        relinked: relinked,
        failed: failed,
    };
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__"))))
