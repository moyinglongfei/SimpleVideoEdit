// JSX 主入口。按计划移动素材项或把新文件导入目标箱。
ExtendJSON.stringify((function (args) {
    var project = app.isDocumentOpen() && app.project;
    if (!project || project.documentID !== args.project_id || project.path !== args.project_path) {
        return {failure: "project_mismatch"};
    }
    var root = project.rootItem;

    // 查找一个层级的素材箱，遇到同名箱时交给调用者处理。
    function findBin(parent, name) {
        var found = null;
        for (var i = 0; i < parent.children.numItems; i++) {
            var child = parent.children[i];
            if (child.type === ProjectItemType.BIN && child.name === name) {
                if (found) throw {code: "ambiguous_bin"};
                found = child;
            }
        }
        return found;
    }

    // 逐级解析素材箱路径，执行阶段才新建缺失的箱子。
    function resolveBin(path, create) {
        var parent = root;
        for (var i = 0; i < path.length; i++) {
            var child = findBin(parent, path[i]);
            if (!child && create) child = parent.createBin(path[i]);
            if (!child) return null;
            parent = child;
        }
        return parent;
    }

    // 读回目标箱的直接子项以确认移动或导入落点。
    function hasItem(bin, job) {
        for (var i = 0; i < bin.children.numItems; i++) {
            var item = bin.children[i];
            if (job.item_id ? item.nodeId === job.item_id :
                item.type !== ProjectItemType.BIN && !item.isSequence() && item.getMediaPath() === job.source_path) {
                return true;
            }
        }
        return false;
    }

    var prepared = [];
    try {
        var itemRefs = {}, media = projectMedia(project, itemRefs).media_items;
        for (var i = 0; i < args.jobs.length; i++) {
            var job = args.jobs[i];
            var item = job.item_id ? itemRefs[job.item_id] : null;
            if (job.item_id && (!item || media[job.item_id].source_path !== job.source_path)) {
                return {failure: "asset_item_changed"};
            }
            resolveBin(job.bin_path, false);
            prepared.push({job: job, item: item});
        }
    } catch (error) {
        return {failure: error.code || "edit_failed"};
    }

    var result = {project_id: project.documentID, moved: 0, imported: 0, unchanged: 0, organization_errors: {}};
    for (var n = 0; n < prepared.length; n++) {
        var entry = prepared[n], job = entry.job;
        try {
            var bin = resolveBin(job.bin_path, true);
            if (!bin) throw {code: "bin_create_failed"};
            if (entry.item) {
                if (hasItem(bin, job)) {
                    result.unchanged++;
                } else {
                    entry.item.moveBin(bin);
                    if (!hasItem(bin, job)) throw {code: "asset_move_failed"};
                    result.moved++;
                }
            } else {
                var file = new File(job.source_path);
                if (file.fsName !== job.source_path || !file.exists ||
                    !project.importFiles([job.source_path], true, bin, false) || !hasItem(bin, job)) {
                    throw {code: "media_import_failed"};
                }
                result.imported++;
            }
        } catch (error) {
            result.organization_errors[n] = {source_path: job.source_path, code: error.code || "edit_failed"};
        }
    }
    return result;
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__"))))
