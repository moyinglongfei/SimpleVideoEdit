return projectOperation(function () {
    var project = currentProject(args.project_path);
    var mapping = args.path_map || {};
    var normalized = {};
    for (var key in mapping) {
        if (!mapping.hasOwnProperty(key)) continue;
        var normKey = File.fs === "Windows" ? String(key).toLowerCase() : String(key);
        normalized[normKey] = String(mapping[key]);
    }

    var relinked = [];
    var skipped = [];
    var failed = [];
    var seqExtRe = /\.(png|jpe?g|tiff?|tga|exr|dpx|cin|bmp|sgi|hdr|iff)$/i;

    for (var i = 1; i <= project.numItems; i++) {
        var item = project.item(i);
        if (!(item instanceof FootageItem)) continue;
        var oldPath = footagePath(item);
        if (!oldPath) continue;
        var lookup = File.fs === "Windows" ? oldPath.toLowerCase() : oldPath;
        if (!normalized.hasOwnProperty(lookup)) continue;

        var newPath = normalized[lookup];
        var targetFile = new File(newPath);
        if (!targetFile.exists) {
            failed.push({item_id: item.id, old_path: oldPath, new_path: newPath, reason: "target_missing"});
            continue;
        }
        // 避免把图片序列误替换为单张静帧
        var isImageSeq = item.mainSource instanceof FileSource && !item.mainSource.isStill && seqExtRe.test(oldPath);
        if (isImageSeq) {
            skipped.push({item_id: item.id, old_path: oldPath, reason: "image_sequence"});
            continue;
        }
        try {
            item.replace(targetFile);
            relinked.push({item_id: item.id, old_path: oldPath, new_path: String(targetFile.fsName)});
        } catch (error) {
            failed.push({item_id: item.id, old_path: oldPath, new_path: newPath, reason: String(error.message || error)});
        }
    }

    if (relinked.length > 0) {
        saveAep(project, project.file);
    }
    return {
        project_path: project.file ? String(project.file.fsName) : null,
        relinked: relinked,
        skipped: skipped,
        failed: failed,
    };
});
