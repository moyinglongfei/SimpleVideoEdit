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

        var output = item.outputModule(1);
        var templates = output.templates;
        var excludedTemplates = args.excluded_output_templates || [];
        var excludedFormats = args.excluded_output_formats || [];
        var selectedTemplate = null;
        var selectedFormat = null;
        var ext = String(args.output_extension || ".mp4").toLowerCase();

        function inList(list, value) {
            for (var i = 0; i < list.length; i++) {
                if (String(list[i]).toLowerCase() === String(value).toLowerCase()) return true;
            }
            return false;
        }

        function currentFormat() {
            try { return String(output.getSettings(GetSettingsFormat.STRING).Format || ""); }
            catch (error) { return ""; }
        }

        function inspectTemplates() {
            var summary = {};
            for (var i = 0; i < templates.length; i++) {
                var name = templates[i];
                if (/^_HIDDEN/.test(name)) continue;
                try {
                    output.applyTemplate(name);
                    summary[name] = currentFormat();
                } catch (error) {}
            }
            return summary;
        }

        function formatMatchesExtension(fmt, extension) {
            if (extension === ".mp4") return /h\.?264/i.test(fmt) || /aftercodecs\s*\.?mp4/i.test(fmt) || /\bmp4\b/i.test(fmt);
            if (extension === ".mov") return /quicktime/i.test(fmt) || /aftercodecs\s*\.?mov/i.test(fmt);
            if (extension === ".avi") return /^avi$/i.test(fmt) || /\bavi\b/i.test(fmt);
            if (extension === ".mp3") return /^mp3$/i.test(fmt) || /\bmp3\b/i.test(fmt);
            if (extension === ".wav") return /^wav$/i.test(fmt) || /\bwav\b/i.test(fmt);
            if (extension === ".aif" || extension === ".aiff") return /aiff/i.test(fmt);
            if (extension === ".png") return /png/i.test(fmt);
            if (extension === ".jpg" || extension === ".jpeg") return /jpe?g/i.test(fmt);
            if (extension === ".tif" || extension === ".tiff") return /tiff?/i.test(fmt);
            if (extension === ".exr") return /openexr|\bexr\b/i.test(fmt);
            if (extension === ".psd") return /photoshop|\bpsd\b/i.test(fmt);
            if (extension === ".tga") return /targa|\btga\b/i.test(fmt);
            if (extension === ".dpx") return /dpx|cineon/i.test(fmt);
            return true;
        }

        if (args.output_template) {
            try {
                output.applyTemplate(args.output_template);
                selectedTemplate = args.output_template;
                selectedFormat = currentFormat();
            } catch (error) {
                failProject("ae_export_template_invalid", {
                    output_template: args.output_template,
                    available_templates: inspectTemplates(),
                    native_error: String(error.message || error),
                });
            }
        } else if (args.output_format) {
            var wanted = String(args.output_format).toLowerCase();
            // 1. 优先支持偏好里直接填了已保存模板名
            for (var n0 = 0; n0 < templates.length; n0++) {
                if (String(templates[n0]).toLowerCase() === wanted) {
                    try {
                        output.applyTemplate(templates[n0]);
                        selectedTemplate = templates[n0];
                        selectedFormat = currentFormat();
                        break;
                    } catch (error) {}
                }
            }
            // 2. 精确匹配模板实际 Format，其次子串匹配
            if (!selectedTemplate) {
                var partialTemplate = null;
                var partialFormat = null;
                for (var f = 0; f < templates.length; f++) {
                    if (/^_HIDDEN/.test(templates[f])) continue;
                    try {
                        output.applyTemplate(templates[f]);
                        var fmt = currentFormat();
                        var lowerFmt = fmt.toLowerCase();
                        if (lowerFmt === wanted) {
                            selectedTemplate = templates[f];
                            selectedFormat = fmt;
                            break;
                        }
                        if (!partialTemplate && lowerFmt.indexOf(wanted) !== -1) {
                            partialTemplate = templates[f];
                            partialFormat = fmt;
                        }
                    } catch (error) {}
                }
                if (!selectedTemplate && partialTemplate) {
                    output.applyTemplate(partialTemplate);
                    selectedTemplate = partialTemplate;
                    selectedFormat = partialFormat;
                }
            }
            if (!selectedTemplate) {
                failProject("ae_export_template_invalid", {
                    output_format: args.output_format,
                    hint: "AE ExtendScript 中 Format 为只读，请在 AE「编辑 → 模板 → 输出模块」中保存对应格式的模板。",
                    available_templates: inspectTemplates(),
                });
            }
        } else {
            var candidates = [];
            if (excludedTemplates.length) {
                if (ext === ".mp4") {
                    for (var a0 = 0; a0 < templates.length; a0++) {
                        if (/aftercodecs/i.test(templates[a0])) candidates.push(templates[a0]);
                    }
                }
                for (var s = 0; s < templates.length; s++) {
                    if (/software|\u8f6f\u4ef6/i.test(templates[s])) candidates.push(templates[s]);
                }
            }
            if (ext === ".mp4") {
                for (var j = 0; j < templates.length; j++) {
                    if (/h\.?264/i.test(templates[j]) && /15\s*Mbps/i.test(templates[j])) candidates.push(templates[j]);
                }
                for (var k = 0; k < templates.length; k++) if (/h\.?264/i.test(templates[k])) candidates.push(templates[k]);
                for (var a = 0; a < templates.length; a++) if (/aftercodecs/i.test(templates[a])) candidates.push(templates[a]);
            }
            for (var t = 0; t < templates.length; t++) {
                if (!/^_HIDDEN/.test(templates[t])) candidates.push(templates[t]);
            }

            for (var n = 0; n < candidates.length; n++) {
                var candidate = candidates[n];
                if (inList(excludedTemplates, candidate)) continue;
                try {
                    output.applyTemplate(candidate);
                    var candFmt = currentFormat();
                    if (formatMatchesExtension(candFmt, ext) && !inList(excludedFormats, candFmt)) {
                        selectedTemplate = candidate;
                        selectedFormat = candFmt;
                        break;
                    }
                } catch (error) {}
            }
            if (!selectedTemplate) {
                failProject("ae_export_template_invalid", {
                    output_extension: ext,
                    hint: "请在 AE「编辑 → 模板 → 输出模块」中保存对应格式（如 AfterCodecs .mp4 或 H.264）的模板。",
                    available_templates: inspectTemplates(),
                });
            }
        }

        applyExportSettings(output, args.output_settings, ["Format", "Output File Info", "Post-Render Action"], "output");
        selectedFormat = currentFormat() || selectedFormat;
        output.postRenderAction = PostRenderAction.NONE;
        output.file = new File(args.output_path);

        var hasCustomStart = args.start_seconds !== null && args.start_seconds !== undefined;
        var hasCustomEnd = args.end_seconds !== null && args.end_seconds !== undefined;
        var spanStart = 0;
        var spanDuration = comp.duration;
        var effectiveRange = args.export_range || "entire";
        if (hasCustomStart || hasCustomEnd) {
            spanStart = hasCustomStart ? Number(args.start_seconds) : 0;
            var spanEnd = hasCustomEnd ? Number(args.end_seconds) : comp.duration;
            if (isNaN(spanStart) || isNaN(spanEnd) || spanStart < 0 || spanStart >= comp.duration - 1e-6
                    || spanEnd <= spanStart || spanEnd > comp.duration + 1e-6) {
                failProject("ae_export_range_invalid", {
                    start_seconds: spanStart,
                    end_seconds: spanEnd,
                    comp_duration: comp.duration,
                });
            }
            if (spanEnd > comp.duration) spanEnd = comp.duration;
            spanDuration = spanEnd - spanStart;
            if (spanDuration + 1e-6 < comp.frameDuration) {
                failProject("ae_export_range_invalid", {
                    start_seconds: spanStart,
                    end_seconds: spanEnd,
                    frame_duration: comp.frameDuration,
                });
            }
            effectiveRange = "custom";
        } else if (args.export_range === "work_area") {
            spanStart = comp.workAreaStart;
            spanDuration = comp.workAreaDuration;
        }

        item.timeSpanStart = 0;
        item.timeSpanDuration = comp.duration;
        item.timeSpanStart = spanStart;
        item.timeSpanDuration = spanDuration;
        item.skipFrames = 0;
        if (typeof item.queueItemNotify === "boolean") item.queueItemNotify = false;
        item.render = true;
        try {
            queue.render();
        } catch (error) {
            failProject("ae_export_failed", {
                output_template: selectedTemplate,
                output_format: selectedFormat,
                render_stage: "render",
                native_error: String(error.message || error),
                jsx_line: Number(error.line || 0),
            });
        }
        if (queue.item(added[0]).status !== RQItemStatus.DONE) {
            failProject("ae_export_failed", {
                output_template: selectedTemplate,
                output_format: selectedFormat,
                render_stage: "render",
                render_status: String(queue.item(added[0]).status),
            });
        }
        return {
            exported: true,
            project_path: project.file ? String(project.file.fsName) : null,
            comp_id: comp.id,
            output_template: selectedTemplate,
            output_format: selectedFormat,
            render_template: args.render_template || null,
            export_range: effectiveRange,
            start_seconds: item.timeSpanStart,
            duration_seconds: item.timeSpanDuration,
        };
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
