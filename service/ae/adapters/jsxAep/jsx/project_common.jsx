function failProject(code) { throw {projectFailure: code}; }

function projectOperation(execute) {
    try {
        return execute();
    } catch (error) {
        if (error && error.projectFailure) return {failure: error.projectFailure};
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

function autoSaveAep(project, result) {
    try {
        saveAep(project, project.file);
        result.saved = true;
    } catch (error) {
        result.saved = false;
        result.save_error = {code: "ae_project_save_failed",
            message: "AE 未能保存已完成的编辑。可用 ae_save_project 重试保存。"};
    }
    result.snapshot = projectState(project);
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
    if (project.activeItem instanceof CompItem && project.activeItem.id === comp.id) return true;
    var viewer = comp.openInViewer();
    if (!viewer) return false;
    viewer.setActive();
    return project.activeItem instanceof CompItem && project.activeItem.id === comp.id;
}

function projectState(project) {
    var file = project.file, active = project.activeItem, rootId = project.rootFolder.id;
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
            composition.layers = [];
            for (var index = 1; index <= item.numLayers; index++) {
                composition.layers.push(layerState(item.layer(index)));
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
