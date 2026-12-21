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

    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    var queue = project.renderQueue;
    if (queue.rendering) failProject("ae_render_queue_busy");
    var resolution = {full: "Full", half: "Half", quarter: "Quarter"}[args.resolution || "half"];
    if (!resolution) failProject("ae_frame_resolution_unavailable");

    var frames = [], originalItems = [], addedItems = [], failure = null;
    var nativeResolutionApplied = true;
    var frameStep = comp.frameDuration;
    for (var i = 0; i < args.requests.length; i++) {
        var requested = args.requests[i].time_seconds;
        if (requested == null) requested = comp.time;
        if (!(frameStep > 0 && requested >= 0 && requested < comp.duration)) {
            return {failure: "ae_frame_out_of_range", details: {frame_index: i + 1}};
        }
        var frame = aeCoveringFrame(requested, comp.duration, frameStep);
        frame.timecode = timeToCurrentFormat(frame.time_seconds + comp.displayStartTime, comp.frameRate, false);
        frames.push(frame);
    }

    app.beginSuppressDialogs();
    try {
        suspendRenderQueue(queue, originalItems);
        var template = null;
        for (var index = 0; index < frames.length; index++) {
            var item = queue.items.add(comp);
            addedItems.push(queue.numItems);
            try {
                item.setSetting("Resolution", resolution);
                var actualResolution = item.getSetting("Resolution-str");
                if (String(actualResolution).toLowerCase() !== resolution.toLowerCase()) nativeResolutionApplied = false;
            } catch (error) {
                nativeResolutionApplied = false;
            }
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
            if (queue.item(addedItems[n]).status !== RQItemStatus.DONE)
                failProject("ae_frame_export_failed", {frame_index: n + 1, render_status: String(queue.item(addedItems[n]).status)});
        }
    } catch (error) {
        failure = error;
    } finally {
        try { restoreRenderQueue(queue, originalItems, addedItems, failure); }
        finally { app.endSuppressDialogs(false); }
    }
    if (failure) throw failure;
    return {project_path: project.file ? String(project.file.fsName) : null, comp_id: comp.id,
        resolution: args.resolution || "half", composition_width: comp.width, composition_height: comp.height,
        native_resolution_applied: nativeResolutionApplied,
        render_format: template.extension, render_template: template.name, frames: frames};
});
