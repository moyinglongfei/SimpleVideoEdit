function failProject(code, details) { throw {projectFailure: code, details: details}; }

function projectOperation(execute) {
    try {
        return execute();
    } catch (error) {
        if (error && error.projectFailure) {
            var result = {failure: error.projectFailure};
            if (error.details != null) result.details = error.details;
            return result;
        }
        throw error;
    }
}

function sameProjectFile(left, right) {
    if (!left || !right) return false;
    var leftPath = String(left.fsName), rightPath = String(right.fsName);
    return File.fs === "Windows" ? leftPath.toLowerCase() === rightPath.toLowerCase() : leftPath === rightPath;
}

function currentProject(expectedPath) {
    var project = app.project;
    if (!project) failProject("ae_no_project");
    if (expectedPath && !sameProjectFile(project.file, new File(expectedPath))) failProject("ae_project_mismatch");
    if (args.expected_native_revision != null && project.revision !== args.expected_native_revision) {
        failProject("ae_project_changed");
    }
    return project;
}

function targetComposition(project, compId) {
    var comp = compId == null ? project.activeItem : project.itemByID(compId);
    if (!(comp instanceof CompItem)) failProject(compId == null ? "ae_no_active_composition" : "ae_composition_not_found");
    return comp;
}

function suspendRenderQueue(queue, suspended) {
    if (queue.rendering) failProject("ae_render_queue_busy");
    for (var i = 1; i <= queue.numItems; i++) {
        var item = queue.item(i);
        if (item.status === RQItemStatus.WILL_CONTINUE || item.status === RQItemStatus.RENDERING) {
            failProject("ae_render_queue_busy");
        }
    }
    for (var j = 1; j <= queue.numItems; j++) {
        var queued = queue.item(j);
        if (queued.status !== RQItemStatus.QUEUED) continue;
        suspended.push(j);
        queued.render = false;
        if (queued.status !== RQItemStatus.UNQUEUED) failProject("ae_render_queue_restore_failed", {queue_index: j});
    }
}

function restoreRenderQueue(queue, suspended, added, failure) {
    var errors = [];
    for (var i = added.length - 1; i >= 0; i--) {
        try { queue.item(added[i]).remove(); }
        catch (error) { errors.push({action: "remove_preview_item", queue_index: added[i], message: String(error.message || error)}); }
    }
    for (var j = 0; j < suspended.length; j++) {
        try {
            var item = queue.item(suspended[j]);
            if (item.status === RQItemStatus.QUEUED) continue;
            if (item.status !== RQItemStatus.UNQUEUED) throw new Error("Unexpected render queue status: " + item.status);
            item.render = true;
            if (item.status !== RQItemStatus.QUEUED) throw new Error("Render item was not requeued");
        } catch (error) {
            errors.push({action: "restore_queued_item", queue_index: suspended[j], message: String(error.message || error)});
        }
    }
    if (errors.length) {
        var details = {cleanup_errors: errors};
        if (failure) {
            details.native_error = String(failure.details && failure.details.native_error || failure.projectFailure || failure.message || failure);
            if (failure.details && failure.details.output_template) details.output_template = failure.details.output_template;
        }
        failProject("ae_render_queue_restore_failed", details);
    }
}

function saveAep(project, target) {
    try {
        if (target && !sameProjectFile(project.file, target)) project.save(target);
        else project.save();
    } catch (error) {
        failProject("ae_project_save_failed");
    }
    var actual = project.file;
    if (!actual || !actual.exists || (target && !sameProjectFile(actual, target)) || project.dirty === true) {
        failProject("ae_project_save_failed");
    }
}

function autoSaveAep(project, result, detailIds) {
    if (args.defer_save === true) {
        result.deferred = true;
        result.revision = project.revision;
        result.project_path = project.file ? String(project.file.fsName) : null;
        result.active_comp_id = project.activeItem instanceof CompItem ? project.activeItem.id : null;
        result.detail_comp_ids = detailIds || [];
        return result;
    }
    try {
        saveAep(project, project.file);
        result.saved = true;
    } catch (error) {
        result.saved = false;
        result.save_error = {code: "ae_project_save_failed",
            message: "AE 未能保存已完成的编辑。可用 ae_save_project 重试保存。"};
    }
    result.snapshot = projectState(project, detailIds);
    return result;
}

function prepareProjectSwitch() {
    var project = app.project;
    if (!project) return;
    if (project.file) {
        if (project.dirty !== false) {
            saveAep(project, project.file);
            return projectState(project);
        }
    } else if (project.numItems || project.dirty !== false) {
        failProject("ae_unsaved_project");
    }
}

function compositionState(comp) {
    var parents = comp.usedIn || [], parentIds = [], seen = {};
    for (var i = 0; i < parents.length; i++) {
        var id = parents[i].id;
        if (seen[id]) continue;
        seen[id] = true;
        parentIds.push(id);
    }
    parentIds.sort(function (a, b) { return a - b; });
    return {comp_id: comp.id, name: comp.name, width: comp.width, height: comp.height, pixel_aspect: comp.pixelAspect,
        duration_seconds: comp.duration, frame_rate: comp.frameRate, layer_count: comp.numLayers,
        display_start_seconds: comp.displayStartTime, drop_frame: comp.dropFrame,
        parent_comp_ids: parentIds.length ? parentIds : null};
}

function activateComposition(project, comp) {
    if (!(comp instanceof CompItem)) failProject("ae_composition_not_found");
    var viewer = comp.openInViewer();
    if (!viewer) return false;
    viewer.setActive();
    if (!(project.activeItem instanceof CompItem) || project.activeItem.id !== comp.id) return false;
    // 命令 4 为 Close。仅在合成查看器有焦点时调用，避免关闭工程。
    var remaining = project.numItems + 1, closed = {};
    while (remaining-- > 0) {
        var current = project.activeItem;
        if (!(current instanceof CompItem)) break;
        viewer = app.activeViewer;
        if (!viewer || viewer.type !== ViewerType.VIEWER_COMPOSITION) {
            if (closed[current.id]) break;
            viewer = current.openInViewer();
        }
        if (!viewer || viewer.type !== ViewerType.VIEWER_COMPOSITION) break;
        if (!viewer.active) viewer.setActive();
        if (!viewer.active || !(project.activeItem instanceof CompItem)) break;
        var closingId = project.activeItem.id;
        closed[closingId] = true;
        app.executeCommand(4);
        if (app.activeViewer === viewer && project.activeItem instanceof CompItem && project.activeItem.id === closingId) break;
    }
    viewer = comp.openInViewer();
    if (!viewer) return false;
    viewer.setActive();
    return project.activeItem instanceof CompItem && project.activeItem.id === comp.id;
}

function projectState(project, detailIds) {
    var file = project.file, active = project.activeItem, rootId = project.rootFolder.id;
    if (detailIds == null) detailIds = active instanceof CompItem ? [active.id] : [];
    var detailed = {};
    for (var detail = 0; detail < detailIds.length; detail++) detailed[detailIds[detail]] = true;
    var compositions = [], folders = [], mediaPaths = [], mediaFolderIds = {};
    for (var i = 1; i <= project.numItems; i++) {
        var item = project.item(i);
        if (item instanceof FolderItem) {
            var parentId = item.parentFolder.id;
            folders.push({folder_id: item.id, parent_folder_id: parentId === rootId ? null : parentId, name: item.name});
        } else if (item instanceof FootageItem) {
            var path = footagePath(item);
            if (!path) continue;
            if (!mediaFolderIds[path]) {
                mediaPaths.push(path);
                mediaFolderIds[path] = [];
            }
            var folderId = item.parentFolder.id;
            if (folderId !== rootId) mediaFolderIds[path].push(folderId);
        } else if (item instanceof CompItem) {
            var composition = compositionState(item);
            if (detailed[item.id]) {
                composition.layers = [];
                for (var index = 1; index <= item.numLayers; index++) {
                    composition.layers.push(layerState(item.layer(index)));
                }
            }
            compositions.push(composition);
        }
    }
    return {project_path: file ? String(file.fsName) : null,
        project_name: file ? File.decode(file.name).replace(/\.aep$/i, "") : null,
        revision: project.revision, dirty: typeof project.dirty === "boolean" ? project.dirty : null,
        bits_per_channel: project.bitsPerChannel, item_count: project.numItems,
        active_comp_id: active instanceof CompItem ? active.id : null, compositions: compositions,
        folders: folders, media_paths: mediaPaths, media_folder_ids: mediaFolderIds};
}
