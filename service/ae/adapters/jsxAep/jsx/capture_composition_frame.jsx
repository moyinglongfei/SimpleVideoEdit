return projectOperation(function () {
    function chooseStillTemplate(item) {
        var templates = item.outputModule(1).templates;
        var formats = [
            {pattern: /png/i, extension: "png"},
            {pattern: /tiff?/i, extension: "tif"},
            {pattern: /photoshop|psd/i, extension: "psd"},
            {pattern: /jpe?g/i, extension: "jpg"}
        ];
        var selected = null, priority = formats.length;
        for (var i = 0; i < templates.length && priority > 0; i++) {
            var format;
            try {
                item.outputModule(1).applyTemplate(templates[i]);
                format = item.outputModule(1).getSettings(GetSettingsFormat.STRING).Format;
            } catch (error) {
                continue;
            }
            for (var j = 0; j < priority; j++) {
                if (formats[j].pattern.test(format)) {
                    selected = {name: templates[i], extension: formats[j].extension};
                    priority = j;
                    break;
                }
            }
        }
        return selected;
    }

    var project = currentProject(args.project_path), comp = project.activeItem;
    if (!(comp instanceof CompItem)) failProject("ae_no_active_composition");
    if (args.comp_id != null && args.comp_id !== comp.id) failProject("ae_composition_mismatch");
    var queue = project.renderQueue;
    if (queue.rendering) failProject("ae_render_queue_busy");

    var frames = [], originalItems = [], addedItems = [], failure = null, restored = true;
    var frameStep = comp.frameDuration;
    for (var i = 0; i < args.requests.length; i++) {
        var requested = args.requests[i].time_seconds;
        if (requested == null) requested = comp.time;
        if (!(frameStep > 0 && requested >= 0 && requested < comp.duration)) {
            return {failure: "ae_frame_out_of_range", details: {frame_index: i + 1}};
        }
        var number = Math.min(Math.ceil(comp.duration / frameStep - 1e-7) - 1, Math.floor(requested / frameStep + 1e-7));
        var seconds = number * frameStep;
        frames.push({frame_number: number, time_seconds: seconds,
            timecode: timeToCurrentFormat(seconds + comp.displayStartTime, comp.frameRate, false)});
    }

    app.beginSuppressDialogs();
    try {
        for (var k = 1; k <= queue.numItems; k++) {
            var existing = queue.item(k);
            if (existing.render) {
                originalItems.push(existing);
                existing.render = false;
            }
        }
        var template = null;
        for (var index = 0; index < frames.length; index++) {
            var item = queue.items.add(comp);
            addedItems.push(item);
            if (!template) template = chooseStillTemplate(item);
            if (!template) failProject("ae_frame_still_template_missing");
            item.outputModule(1).applyTemplate(template.name);
            var output = item.outputModule(1);
            output.postRenderAction = PostRenderAction.NONE;
            output.file = new File(args.requests[index].output_stem + "." + template.extension);
            item.timeSpanDuration = frameStep;
            item.timeSpanStart = frames[index].time_seconds;
            item.skipFrames = 0;
            if (typeof item.queueItemNotify === "boolean") item.queueItemNotify = false;
            item.render = true;
        }
        queue.render();
        for (var n = 0; n < addedItems.length; n++) {
            if (addedItems[n].status !== RQItemStatus.DONE) {
                return {failure: "ae_frame_export_failed", details: {frame_index: n + 1}};
            }
        }
    } catch (error) {
        failure = error;
    } finally {
        for (var a = addedItems.length - 1; a >= 0; a--) {
            try { addedItems[a].remove(); } catch (removeError) { restored = false; }
        }
        for (var b = 0; b < originalItems.length; b++) {
            try { originalItems[b].render = true; } catch (restoreError) { restored = false; }
        }
        app.endSuppressDialogs(false);
        if (!restored) failProject("ae_render_queue_restore_failed");
    }
    if (failure) throw failure;
    return {project_path: project.file ? String(project.file.fsName) : null, comp_id: comp.id,
        render_format: template.extension, render_template: template.name, frames: frames};
});
