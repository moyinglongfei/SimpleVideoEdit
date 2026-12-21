return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    var queue = project.renderQueue, original = [], added = [], item = null, failure = null;
    if (queue.rendering) failProject("ae_render_queue_busy");
    app.beginSuppressDialogs();
    try {
        suspendRenderQueue(queue, original);
        item = queue.items.add(comp);
        added.push(queue.numItems);
        if (args.render_template) {
            try { item.applyTemplate(args.render_template); }
            catch (error) { failProject("ae_export_render_template_invalid", {render_templates: item.templates, native_error: String(error.message || error)}); }
        } else {
            try { item.setSetting("Resolution", "Full"); } catch (error) {}
        }
        applyExportSettings(item, args.render_settings, ["Time Span", "Time Span Start", "Time Span Duration", "Skip Frames"], "render");
        var templates = item.outputModule(1).templates, candidates = [], selected = null;
        var excluded = args.excluded_output_templates || [];
        if (args.output_template) candidates.push(args.output_template);
        else {
            if (excluded.length) {
                for (var s = 0; s < templates.length; s++) {
                    if (/software|\u8f6f\u4ef6/i.test(templates[s])) candidates.push(templates[s]);
                }
            }
            for (var j = 0; j < templates.length; j++) {
                if (/h\.?264/i.test(templates[j]) && /15\s*Mbps/i.test(templates[j])) candidates.push(templates[j]);
            }
            for (var k = 0; k < templates.length; k++) if (/h\.?264/i.test(templates[k])) candidates.push(templates[k]);
            for (var t = 0; t < templates.length; t++) if (!/h\.?264/i.test(templates[t])) candidates.push(templates[t]);
        }
        for (var n = 0; n < candidates.length; n++) {
            var skipped = false;
            for (var e = 0; e < excluded.length; e++) if (excluded[e] === candidates[n]) skipped = true;
            if (skipped) continue;
            try {
                item.outputModule(1).applyTemplate(candidates[n]);
                if (/h\.?264/i.test(item.outputModule(1).getSettings(GetSettingsFormat.STRING).Format)) {
                    selected = candidates[n];
                    break;
                }
            } catch (error) {}
        }
        if (!selected) failProject("ae_export_template_invalid");
        applyExportSettings(item.outputModule(1), args.output_settings, ["Format", "Output File Info", "Post-Render Action"], "output");
        var output = item.outputModule(1);
        output.postRenderAction = PostRenderAction.NONE;
        output.file = new File(args.output_path);
        item.timeSpanStart = 0;
        item.timeSpanDuration = args.export_range === "work_area" ? comp.workAreaDuration : comp.duration;
        if (args.export_range === "work_area") item.timeSpanStart = comp.workAreaStart;
        item.skipFrames = 0;
        if (typeof item.queueItemNotify === "boolean") item.queueItemNotify = false;
        item.render = true;
        try {
            queue.render();
        } catch (error) {
            failProject("ae_export_failed", {output_template: selected, render_stage: "render",
                native_error: String(error.message || error), jsx_line: Number(error.line || 0)});
        }
        if (queue.item(added[0]).status !== RQItemStatus.DONE) failProject("ae_export_failed", {
            output_template: selected, render_stage: "render", render_status: String(queue.item(added[0]).status)});
        return {exported: true, project_path: project.file ? String(project.file.fsName) : null,
            comp_id: comp.id, output_template: selected, render_template: args.render_template || null};
    } catch (error) {
        failure = error;
        throw error;
    } finally {
        try { restoreRenderQueue(queue, original, added, failure); }
        finally { app.endSuppressDialogs(false); }
    }

    function applyExportSettings(target, settings, reserved, kind) {
        if (!settings) return;
        var available = target.getSettings(GetSettingsFormat.STRING_SETTABLE), keys = [], invalid = [];
        for (var key in available) if (available.hasOwnProperty(key)) keys.push(key);
        for (var name in settings) {
            if (!settings.hasOwnProperty(name)) continue;
            var blocked = false;
            for (var r = 0; r < reserved.length; r++) if (reserved[r] === name) blocked = true;
            if (blocked || !available.hasOwnProperty(name)) invalid.push(name);
        }
        if (invalid.length) failProject("ae_export_settings_invalid", {settings_kind: kind, invalid_settings: invalid, available_settings: keys});
        try { target.setSettings(settings); }
        catch (error) { failProject("ae_export_settings_invalid", {settings_kind: kind, available_settings: keys, native_error: String(error.message || error)}); }
    }
});
