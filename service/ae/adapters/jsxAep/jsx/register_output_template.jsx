return projectOperation(function () {
    var seedFile = new File(args.seed_project_path);
    if (!seedFile.exists) failProject("ae_export_template_invalid", {seed_project_path: args.seed_project_path});

    var explicitIndex = args.item_index ? Number(args.item_index) : 0;
    var explicitName = args.template_name ? String(args.template_name) : "";
    var targetFormat = args.target_format ? String(args.target_format) : "";
    var outputExtension = args.output_extension ? String(args.output_extension).toLowerCase() : "";
    var seedHints = args.seed_hints || [];
    var overwrite = args.overwrite === true;

    var returnPath = args.return_project_path ? String(args.return_project_path) : null;
    if (!returnPath && app.project && app.project.file) returnPath = String(app.project.file.fsName);

    function trimStr(str) {
        return String(str || "").replace(/^\s+|\s+$/g, "");
    }

    function utf8Bytes(str) {
        var bytes = 0;
        for (var i = 0; i < str.length; i++) {
            var code = str.charCodeAt(i);
            if (code < 0x80) bytes += 1;
            else if (code < 0x800) bytes += 2;
            else if (code >= 0xD800 && code <= 0xDBFF) { bytes += 4; i++; }
            else bytes += 3;
        }
        return bytes;
    }

    function shortHash(str) {
        var h = 2166136261;
        for (var i = 0; i < str.length; i++) {
            h ^= str.charCodeAt(i);
            h = (h * 16777619) >>> 0;
        }
        var hex = h.toString(16);
        while (hex.length < 6) hex = "0" + hex;
        return hex.substring(0, 6);
    }

    function makeTemplateName(fmt) {
        var cleaned = trimStr(String(fmt || "").replace(/["\u201c\u201d<>:\/\\|?*\r\n\t]+/g, "").replace(/\s+/g, " "));
        if (!cleaned) cleaned = "Output";
        var name = "SVE " + cleaned;
        if (utf8Bytes(name) <= 31) return name;
        var suffix = " " + shortHash(name);
        var budget = 31 - utf8Bytes(suffix);
        var out = "";
        var used = 0;
        for (var i = 0; i < name.length; i++) {
            var ch = name.charAt(i);
            var w = utf8Bytes(ch);
            if (used + w > budget) break;
            out += ch;
            used += w;
        }
        return trimStr(out) + suffix;
    }

    function hasTemplateName(templates, name) {
        var lower = String(name).toLowerCase();
        for (var i = 0; i < templates.length; i++) {
            if (String(templates[i]).toLowerCase() === lower) return templates[i];
        }
        return null;
    }

    function formatMatchesExtension(fmt, ext) {
        if (!ext) return true;
        if (ext === ".mp4") return /h\.?264/i.test(fmt) || /aftercodecs\s*\.?mp4/i.test(fmt) || /\bmp4\b/i.test(fmt);
        if (ext === ".mov") return /quicktime/i.test(fmt) || /aftercodecs\s*\.?mov/i.test(fmt);
        if (ext === ".avi") return /^avi$/i.test(fmt) || /\bavi\b/i.test(fmt);
        if (ext === ".mp3") return /^mp3$/i.test(fmt) || /\bmp3\b/i.test(fmt);
        if (ext === ".wav") return /^wav$/i.test(fmt) || /\bwav\b/i.test(fmt);
        if (ext === ".aif" || ext === ".aiff") return /aiff/i.test(fmt);
        if (ext === ".png") return /png/i.test(fmt);
        if (ext === ".jpg" || ext === ".jpeg") return /jpe?g/i.test(fmt);
        if (ext === ".tif" || ext === ".tiff") return /tiff?/i.test(fmt);
        if (ext === ".exr") return /openexr|\bexr\b/i.test(fmt);
        if (ext === ".psd") return /photoshop|\bpsd\b/i.test(fmt);
        if (ext === ".tga") return /targa|\btga\b/i.test(fmt);
        if (ext === ".dpx") return /dpx|cineon/i.test(fmt);
        return true;
    }

    function findHint(itemIndex) {
        for (var i = 0; i < seedHints.length; i++) {
            if (Number(seedHints[i].item_index) === itemIndex) return seedHints[i];
        }
        return null;
    }

    function formatMatchRank(actualFmt, wantedFmt) {
        var a = trimStr(actualFmt).toLowerCase();
        var w = trimStr(wantedFmt).toLowerCase();
        if (!a || !w) return 0;
        if (a === w) return 2;
        if (a.indexOf(w) !== -1) return 1;
        return 0;
    }

    // 显式单条注册模式：若当前工程已有同名模板且不要求覆盖，跳过切工程
    if (explicitIndex > 0 && explicitName && !overwrite && app.project) {
        var existingComp = null;
        for (var c = 1; c <= app.project.numItems; c++) {
            if (app.project.item(c) instanceof CompItem) { existingComp = app.project.item(c); break; }
        }
        if (existingComp && !app.project.renderQueue.rendering) {
            var probeItem = app.project.renderQueue.items.add(existingComp);
            var existingName = hasTemplateName(probeItem.outputModule(1).templates, explicitName);
            probeItem.remove();
            if (existingName) {
                return {registered: true, already_exists: true, template_name: existingName};
            }
        }
    }

    app.beginSuppressDialogs();
    var switched = false;
    var seedProject = null;
    try {
        prepareProjectSwitch();
        if (app.project) app.project.close(CloseOptions.DO_NOT_SAVE_CHANGES);
        switched = true;
        seedProject = app.open(seedFile);
        if (!seedProject) failProject("ae_export_template_invalid", {seed_project_path: args.seed_project_path});
        var rq = seedProject.renderQueue;
        if (!rq || rq.numItems < 1) {
            failProject("ae_export_template_invalid", {render_queue_items: 0});
        }

        // 显式单条注册（向后兼容）
        if (explicitIndex > 0 && explicitName) {
            if (rq.numItems < explicitIndex) {
                failProject("ae_export_template_invalid", {item_index: explicitIndex, render_queue_items: rq.numItems});
            }
            var singleOm = rq.item(explicitIndex).outputModule(1);
            var singleFmt = "";
            try { singleFmt = String(singleOm.getSettings(GetSettingsFormat.STRING).Format || ""); } catch (error) {}
            if (!singleFmt) {
                failProject("ae_export_template_invalid", {template_name: explicitName, reason: "missing_output_plugin"});
            }
            singleOm.saveAsTemplate(explicitName);
            return {registered: true, already_exists: false, template_name: explicitName, output_format: singleFmt};
        }

        // 扫描模式：遍历种子工程里所有渲染队列项，并校验本机 AE 真实支持
        var supportedItems = [];
        var supportedFormats = [];
        var unsupportedItems = [];
        var seenFormats = {};

        for (var idx = 1; idx <= rq.numItems; idx++) {
            var om = rq.item(idx).outputModule(1);
            var hint = findHint(idx);
            var fmt = "";
            var settableOk = false;
            try {
                fmt = trimStr(om.getSettings(GetSettingsFormat.STRING).Format || "");
                om.getSettings(GetSettingsFormat.STRING_SETTABLE);
                settableOk = true;
            } catch (error) {}

            if (!fmt || !settableOk) {
                unsupportedItems.push({
                    item_index: idx,
                    fourcc: hint ? String(hint.fourcc || "") : "",
                    reason: "missing_output_plugin",
                });
                continue;
            }

            // 第三方插件在未安装的机器上会被 AE 静默回退为内置格式：通过种子 FourCC 期望关键字拦截
            var expectedKeyword = hint && hint.expected_keyword ? String(hint.expected_keyword).toLowerCase() : "";
            if (expectedKeyword && fmt.toLowerCase().indexOf(expectedKeyword) === -1) {
                unsupportedItems.push({
                    item_index: idx,
                    fourcc: String(hint.fourcc || ""),
                    fallback_format: fmt,
                    reason: "plugin_not_installed_fallback",
                });
                continue;
            }

            supportedItems.push({
                item_index: idx,
                om: om,
                format: fmt,
                fourcc: hint ? String(hint.fourcc || "") : "",
            });
            var fmtKey = fmt.toLowerCase();
            if (!seenFormats[fmtKey]) {
                seenFormats[fmtKey] = true;
                supportedFormats.push(fmt);
            }
        }

        var currentTemplates = rq.item(1).outputModule(1).templates;

        // 分支 1：按指定 target_format 匹配并注册
        if (targetFormat) {
            var best = null;
            var bestRank = 0;
            for (var s = 0; s < supportedItems.length; s++) {
                var rank = formatMatchRank(supportedItems[s].format, targetFormat);
                if (rank > bestRank) {
                    best = supportedItems[s];
                    bestRank = rank;
                    if (rank === 2) break;
                }
            }
            if (!best) {
                return {
                    registered: false,
                    matched: false,
                    target_format: targetFormat,
                    supported_formats: supportedFormats,
                    unsupported_items: unsupportedItems,
                };
            }
            var targetTplName = makeTemplateName(best.format);
            var already = hasTemplateName(currentTemplates, targetTplName);
            if (!already || overwrite) {
                best.om.saveAsTemplate(targetTplName);
            } else {
                targetTplName = already;
            }
            return {
                registered: true,
                matched: true,
                already_exists: Boolean(already && !overwrite),
                template_name: targetTplName,
                output_format: best.format,
                item_index: best.item_index,
                supported_formats: supportedFormats,
                unsupported_items: unsupportedItems,
            };
        }

        // 分支 2：按 output_extension（或全量）注册所有本机支持的种子格式
        var registeredTemplates = [];
        var handledFormats = {};
        for (var k = 0; k < supportedItems.length; k++) {
            var entry = supportedItems[k];
            var key = entry.format.toLowerCase();
            if (handledFormats[key]) continue;
            if (outputExtension && !formatMatchesExtension(entry.format, outputExtension)) continue;
            handledFormats[key] = true;
            var tplName = makeTemplateName(entry.format);
            var existed = hasTemplateName(currentTemplates, tplName);
            if (!existed || overwrite) {
                entry.om.saveAsTemplate(tplName);
                currentTemplates = entry.om.templates;
                registeredTemplates.push({
                    template_name: tplName,
                    output_format: entry.format,
                    item_index: entry.item_index,
                    already_exists: false,
                });
            } else {
                registeredTemplates.push({
                    template_name: existed,
                    output_format: entry.format,
                    item_index: entry.item_index,
                    already_exists: true,
                });
            }
        }
        return {
            registered: registeredTemplates.length > 0,
            registered_templates: registeredTemplates,
            supported_formats: supportedFormats,
            unsupported_items: unsupportedItems,
        };
    } finally {
        try {
            if (switched) {
                if (app.project) app.project.close(CloseOptions.DO_NOT_SAVE_CHANGES);
                if (returnPath) {
                    var origFile = new File(returnPath);
                    if (origFile.exists) app.open(origFile);
                }
            }
        } finally {
            app.endSuppressDialogs(false);
        }
    }
});
