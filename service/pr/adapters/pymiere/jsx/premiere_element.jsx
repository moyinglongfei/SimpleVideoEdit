// JSX 主入口。定位片段、放置素材或执行片段与效果操作。
ExtendJSON.stringify((function (args) {
    var maxTicks = 9007199254740991;

    // 抛出由 Python 层识别的业务错误码。
    function fail(code) {
        throw {code: code};
    }

    // 按内部标识查找片段的效果组件。
    function component(clip, matchName) {
        for (var i = 0; i < clip.components.numItems; i++) {
            if (clip.components[i].matchName === matchName) return clip.components[i];
        }
        fail("unsupported_property");
    }

    function checkLayoutFrame(sequence, layout) {
        if (layout && (Number(sequence.frameSizeHorizontal) !== layout.canvas_width ||
                       Number(sequence.frameSizeVertical) !== layout.canvas_height)) fail("layout_canvas_size_changed");
    }

    function fitMediaToLayout(clip, motion, input) {
        var layout = input.layout_rectangle;
        var source = sourceDimensions(clip.projectItem);
        if (!(source.width > 0 && source.height > 0)) fail("layout_source_size_unavailable");
        if (!motion[4] || !motion[5]) fail("unsupported_property");
        if (motion[4].isTimeVarying() || motion[5].isTimeVarying()) fail("animated_property");

        var angle = (input.rotation_degrees == null ? motion[4].getValue() : input.rotation_degrees) * Math.PI / 180;
        var cosine = Math.cos(angle), sine = Math.sin(angle);
        var rotatedWidth = Math.abs(cosine) * source.width + Math.abs(sine) * source.height;
        var rotatedHeight = Math.abs(sine) * source.width + Math.abs(cosine) * source.height;
        var scale = Math.min(layout.width / rotatedWidth, layout.height / rotatedHeight, 10);
        var anchor = motion[5].getValue();
        var dx = (anchor[0] - 0.5) * source.width * scale;
        var dy = (anchor[1] - 0.5) * source.height * scale;
        return {
            layout_id: layout.layout_id,
            position: {x: layout.center.x + (cosine * dx - sine * dy) / layout.canvas_width,
                       y: layout.center.y + (sine * dx + cosine * dy) / layout.canvas_height},
            scale_percent: scale * 100,
            fitted_width_px: rotatedWidth * scale,
            fitted_height_px: rotatedHeight * scale
        };
    }

    // 应用请求里的画面属性，失败时恢复原值。
    function applyElementProperties(clip, input) {
        var changes = [], fit = null;
        // 登记本次写入的参数及其回滚值。
        function add(param, value, previous) {
            if (!param) fail("unsupported_property");
            if (param.isTimeVarying()) fail("animated_property");
            changes.push({param: param, before: previous === undefined ? param.getValue() : previous, after: value});
        }

        if (input.layout_rectangle || input.position || input.scale_percent != null || input.rotation_degrees != null) {
            var motion = component(clip, "AE.ADBE Motion").properties;
            if (input.layout_rectangle) fit = fitMediaToLayout(clip, motion, input);
            var position = fit ? fit.position : input.position;
            var scale = fit ? fit.scale_percent : input.scale_percent;
            if (position) {
                var point = motion[0].getValue();
                add(motion[0], [position.x, position.y], [point[0], point[1]]);
            }
            if (scale != null) {
                if (!motion[3].getValue()) add(motion[3], true);
                add(motion[1], scale);
            }
            if (input.rotation_degrees != null) add(motion[4], input.rotation_degrees);
        }
        if (input.opacity_percent != null) {
            add(component(clip, "AE.ADBE Opacity").properties[0], input.opacity_percent);
        }

        for (var i = 0; i < changes.length; i++) {
            var change = changes[i];
            try {
                if (change.param.setValue(change.after, true) === false) fail("property_write_failed");
            } catch (error) {
                for (var j = i; j >= 0; j--) {
                    try {
                        if (changes[j].param.setValue(changes[j].before, true) === false) fail("rollback_failed");
                    } catch (restoreError) {
                        fail("rollback_failed");
                    }
                }
                fail("property_write_failed");
            }
        }
        return fit;
    }

    function parameterType(value) {
        var type = typeof value;
        if (type === "boolean" || type === "string" || (type === "number" && isFinite(value))) return type;
        if (!value || type !== "object" || typeof value.length !== "number" || !value.length) return null;
        for (var i = 0; i < value.length; i++) {
            if (typeof value[i] !== "number" || !isFinite(value[i])) return null;
        }
        return "number_array";
    }

    // ExtendJSON 会丢掉数组的内容，以数字键传回原生向量。
    function serializeParameterValue(value) {
        var type = parameterType(value);
        if (!type) return null;
        if (type !== "number_array") return value;
        var result = {};
        for (var i = 0; i < value.length; i++) result[i] = value[i];
        return result;
    }

    function readEffectParameters(clip, input) {
        var effects = {}, matched = 0;
        var normalSpeed = clip.getSpeed() === 1 && !clip.isSpeedReversed();
        for (var i = 0; i < clip.components.numItems; i++) {
            if (input.component_index != null && input.component_index !== i) continue;
            var effect = clip.components[i];
            if (input.effect_name != null && input.effect_name !== effect.displayName && input.effect_name !== effect.matchName) continue;
            matched++;
            var properties = {};
            for (var j = 0; j < effect.properties.numItems; j++) {
                var param = effect.properties[j], frames = {}, value = null;
                var entry = {parameter_index: j, name: param.displayName, supports_keyframes: false,
                    is_time_varying: null, keyframes: frames};
                try { entry.supports_keyframes = !!param.areKeyframesSupported(); } catch (error) {}
                try {
                    entry.is_time_varying = !!param.isTimeVarying();
                    value = entry.is_time_varying ? param.getValueAtTime(clip.inPoint) : param.getValue();
                } catch (error) {}
                if (entry.is_time_varying) {
                    try {
                        var keys = param.getKeys();
                        for (var k = 0; keys && k < keys.length; k++) {
                            var keyValue = null;
                            try { keyValue = param.getValueAtKey(keys[k]); } catch (error) {}
                            if (!parameterType(value)) value = keyValue;
                            frames[k] = {source_ticks: keys[k].ticks,
                                time_seconds: normalSpeed ? ticksToSeconds(Number(keys[k].ticks) - Number(clip.inPoint.ticks) + Number(clip.start.ticks)) : null,
                                value: serializeParameterValue(keyValue)};
                        }
                    } catch (error) {}
                }
                entry.value = serializeParameterValue(value);
                entry.value_type = parameterType(value);
                properties[j] = entry;
            }
            effects[i] = {component_index: i, name: effect.displayName, match_name: effect.matchName, parameters: properties};
        }
        if (!matched && (input.component_index != null || input.effect_name != null)) fail("effect_component_not_found");
        return effects;
    }

    function keyframeParameter(clip, input) {
        if (input.property == null) {
            if (input.component_index >= clip.components.numItems) fail("effect_component_not_found");
            var effect = clip.components[input.component_index];
            if (input.component_match_name && effect.matchName !== input.component_match_name) fail("effect_parameter_mismatch");
            if (input.parameter_index >= effect.properties.numItems) fail("effect_parameter_not_found");
            var selected = effect.properties[input.parameter_index];
            if (input.parameter_name && selected.displayName !== input.parameter_name) fail("effect_parameter_mismatch");
            return selected;
        }
        if (input.property === "opacity_percent") {
            return component(clip, "AE.ADBE Opacity").properties[0];
        }
        var motion = component(clip, "AE.ADBE Motion").properties;
        if (input.property === "scale_percent" && (!motion[3] || motion[3].isTimeVarying() || !motion[3].getValue())) {
            fail("keyframe_nonuniform_scale");
        }
        var indices = {position: 0, scale_percent: 1, rotation_degrees: 4};
        return motion[indices[input.property]];
    }

    // 把序列帧转换为效果参数使用的源素材时间，写入并读回关键帧。
    function applyElementKeyframes(clip, sequence, input) {
        if (clip.getSpeed() !== 1 || clip.isSpeedReversed()) fail("keyframe_speed_unsupported");
        var param = keyframeParameter(clip, input);
        if (!param || !param.areKeyframesSupported()) fail("keyframe_not_supported");

        function readKeys() {
            var list = param.getKeys(), keys = {};
            for (var i = 0; list && i < list.length; i++) keys[list[i].ticks] = list[i];
            return keys;
        }

        function sameNumber(actual, expected) {
            return typeof actual === "number" && typeof expected === "number" && isFinite(actual) &&
                Math.abs(actual - expected) <= Math.max(1, Math.abs(expected)) * 0.000001;
        }

        function sameValue(actual, expected) {
            var type = parameterType(expected);
            if (!type || parameterType(actual) !== type) return false;
            if (type === "number") return sameNumber(actual, expected);
            if (type !== "number_array") return actual === expected;
            if (actual.length !== expected.length) return false;
            for (var i = 0; i < expected.length; i++) {
                if (!sameNumber(actual[i], expected[i])) return false;
            }
            return true;
        }

        // 仅移除本次启用动画或写入时额外生成的关键帧。
        function pruneKeys(keys, keep) {
            for (var key in keys) {
                if (!keep[key]) {
                    try { param.removeKey(keys[key].seconds); } catch (error) {}
                }
            }
            var remaining = readKeys();
            for (var tick in remaining) if (!keep[tick]) param.removeKey(remaining[tick]);
            remaining = readKeys();
            for (var tick in remaining) if (!keep[tick]) fail("keyframe_write_failed");
            return remaining;
        }

        var frame = Number(sequence.timebase), start = Number(clip.start.ticks), end = Number(clip.end.ticks);
        var sourceIn = Number(clip.inPoint.ticks), plan = [], requested = {};
        for (var i = 0; i < input.keyframes.length; i++) {
            var item = input.keyframes[i];
            var ticks = snapToNearestFrame(secondsToTicks(item.time_seconds), frame);
            var sourceTicks = sourceIn + (ticks - start);
            if (!(ticks >= start && ticks < end && ticks <= maxTicks && sourceTicks >= 0 && sourceTicks <= maxTicks)) {
                fail("keyframe_outside_clip");
            }
            var sourceKey = String(sourceTicks);
            if (requested[sourceKey]) fail("keyframe_duplicate_time");
            var time = premiereTimeFromTicks(sourceKey);
            requested[sourceKey] = time;
            var value = (item.value && typeof item.value === "object" && typeof item.value.x === "number") ?
                [item.value.x, item.value.y] : item.value;
            plan.push({ticks: ticks, time: time, value: value});
        }
        plan.sort(function (a, b) { return a.ticks - b.ticks; });

        var wasVarying = param.isTimeVarying(), staticValue = wasVarying ? null : param.getValue();
        var original = wasVarying ? readKeys() : {}, originalValues = {}, keep = {};
        var sample = staticValue;
        if (wasVarying) {
            try { sample = param.getValueAtTime(clip.inPoint); } catch (error) {}
        }
        for (var tick in original) {
            keep[tick] = original[tick];
            if (!parameterType(sample)) {
                try { sample = param.getValueAtKey(original[tick]); } catch (error) {}
            }
        }
        var valueType = parameterType(sample);
        if (!valueType) fail("keyframe_not_supported");
        for (var check = 0; check < plan.length; check++) {
            var value = plan[check].value;
            if (parameterType(value) !== valueType || (valueType === "number_array" && value.length !== sample.length)) {
                fail("keyframe_value_type");
            }
        }
        for (var tick in requested) {
            keep[tick] = requested[tick];
            if (original[tick]) {
                var old = null;
                try { old = param.getValueAtKey(original[tick]); } catch (error) {}
                if (!sameValue(old, old)) fail("keyframe_not_supported");
                originalValues[tick] = old;
            }
        }

        try {
            if (!wasVarying) param.setTimeVarying(true);
            if (!param.isTimeVarying()) fail("keyframe_write_failed");
            var keys = readKeys();
            for (var tick in requested) {
                if (!keys[tick]) {
                    try { param.addKey(requested[tick].seconds); } catch (error) {}
                }
            }
            keys = readKeys();
            for (var tick in requested) if (!keys[tick]) param.addKey(requested[tick]);
            keys = pruneKeys(readKeys(), keep);
            for (var tick in keep) if (!keys[tick]) fail("keyframe_write_failed");
            for (var j = 0; j < plan.length; j++) {
                var entry = plan[j];
                param.setValueAtKey(keys[entry.time.ticks], entry.value, j === plan.length - 1 ? 1 : 0);
            }
            keys = readKeys();
            for (var tick in keep) if (!keys[tick]) fail("keyframe_write_failed");
            for (var tick in keys) if (!keep[tick]) fail("keyframe_write_failed");
            var written = {};
            for (var k = 0; k < plan.length; k++) {
                var entry = plan[k], actual = param.getValueAtKey(keys[entry.time.ticks]);
                if (!sameValue(actual, entry.value)) fail("keyframe_write_failed");
                written[k] = {time_seconds: ticksToSeconds(entry.ticks), time_ticks: String(entry.ticks),
                    source_ticks: entry.time.ticks,
                    value: input.property === "position" ? {x: actual[0], y: actual[1]} : serializeParameterValue(actual)};
            }
            return {keyframes: written};
        } catch (error) {
            try {
                if (wasVarying) {
                    var restored = pruneKeys(readKeys(), original);
                    if (!param.isTimeVarying()) fail("rollback_failed");
                    for (var tick in original) if (!restored[tick]) fail("rollback_failed");
                    for (var tick in originalValues) {
                        param.setValueAtKey(restored[tick], originalValues[tick], 1);
                        if (!sameValue(param.getValueAtKey(restored[tick]), originalValues[tick])) fail("rollback_failed");
                    }
                } else {
                    if (param.isTimeVarying()) param.setTimeVarying(false);
                    if (param.isTimeVarying()) fail("rollback_failed");
                    param.setValue(staticValue, 1);
                    if (!sameValue(param.getValue(), staticValue)) fail("rollback_failed");
                }
            } catch (restoreError) {
                return {mutation_error: "rollback_failed"};
            }
            fail("keyframe_write_failed");
        }
    }

    // 读取新放置片段的静态画面属性。
    function elementProperties(clip) {
        // 读取未使用关键帧的参数值。
        function value(param) {
            try {
                return param && !param.isTimeVarying() ? param.getValue() : null;
            } catch (error) {
                return null;
            }
        }
        var result = {};
        for (var i = 0; i < clip.components.numItems; i++) {
            var item = clip.components[i];
            var params = item.properties;
            if (item.matchName === "AE.ADBE Motion") {
                var position = value(params[0]);
                result.position = position ? {x: position[0], y: position[1]} : null;
                result.scale_percent = value(params[1]);
                result.scale_width_percent = value(params[2]);
                result.uniform_scale = value(params[3]);
                result.rotation_degrees = value(params[4]);
            } else if (item.matchName === "AE.ADBE Opacity") {
                result.opacity_percent = value(params[0]);
            }
        }
        return result;
    }

    // 从素材的 Premiere 元数据中提取原始宽高。
    function sourceDimensions(item) {
        try {
            var columns = ExtendJSON.parse(item.getProjectColumnsMetadata());
            for (var i = 0; i < columns.length; i++) {
                if (columns[i].ColumnID !== "Column.Intrinsic.VideoInfo") continue;
                var match = String(columns[i].ColumnValue).match(/([0-9]+) *[xX×] *([0-9]+)/);
                if (match) return {width: Number(match[1]), height: Number(match[2])};
            }
        } catch (error) {}
        return {};
    }

    // 汇总片段属性、来源和关联音视频时间段。
    function elementSnapshot(target, found, trackType, audio) {
        var clip = found.clip;
        var isVideo = trackType === "video";
        var dimensions = isVideo ? sourceDimensions(clip.projectItem) : {};
        var segments = {};
        segments[clip.nodeId] = segment(found, trackType);
        for (var i = 0; audio && i < audio.length; i++) {
            segments[audio[i].clip.nodeId] = segment(audio[i], "audio");
        }
        return {
            element_id: clip.nodeId, sequence_id: target.sequence_id, name: clip.name,
            track_type: trackType, track_number: found.index, is_graphic: isVideo && clip.isMGT(),
            source_path: clip.projectItem.getMediaPath(),
            source_width: dimensions.width || null, source_height: dimensions.height || null,
            segments: segments, properties: isVideo ? elementProperties(clip) : {}
        };
    }

    // 组装工具结果，尽量附上用于同步的片段快照。
    function resultFor(target, found, trackType, audio) {
        var clip = found.clip;
        var result = {
            project_id: target.project_id,
            sequence_id: target.sequence_id,
            clip_id: clip.nodeId,
            start_seconds: clip.start.seconds,
            end_seconds: clip.end.seconds,
            duration_seconds: clip.duration.seconds
        };
        result[trackType + "_track"] = found.index;
        try {
            result._element = elementSnapshot(target, found, trackType, audio);
            if (args.kind !== "image") {
                var source = result._element.segments[clip.nodeId];
                result.source_in_seconds = source.source_in_seconds;
                result.source_out_seconds = source.source_out_seconds;
            }
        } catch (error) {
            result.catalog_error = "element_snapshot_failed";
        }
        return result;
    }

    // 检查轨道锁定状态及目标区间内的片段和转场冲突。
    function checkTrack(track, start, end) {
        if (track.isLocked()) fail("track_locked");
        for (var i = 0; i < track.clips.numItems; i++) {
            var clip = track.clips[i];
            if (Number(clip.start.ticks) < end && Number(clip.end.ticks) > start) fail("track_occupied");
        }
        for (var j = 0; j < track.transitions.numItems; j++) {
            var transition = track.transitions[j];
            if (Number(transition.start.ticks) < end && Number(transition.end.ticks) > start) fail("track_occupied");
        }
    }

    function sourceRange(item, type) {
        return {start: Number(item.getInPoint(type).ticks), end: Number(item.getOutPoint(type).ticks)};
    }

    // 复用或导入路径匹配且可用的媒体素材。
    function importMedia(project, path) {
        var file = new File(path);
        if (file.fsName !== path || !file.exists) fail("media_import_failed");
        var items = project.rootItem.findItemsMatchingMediaPath(path, true);
        if (!items || !items.length) {
            if (!project.importFiles([path], true, project.rootItem, false)) fail("media_import_failed");
            items = project.rootItem.findItemsMatchingMediaPath(path, true);
        }
        for (var i = 0; items && i < items.length; i++) {
            var item = items[i];
            if (item.getMediaPath() === path && !item.hasProxy() && !item.isOffline() && !item.isSequence()) {
                return item;
            }
        }
        fail("unsupported_media");
    }

    // 记下放置前已有的片段 ID。
    function snapshotTrack(track, known) {
        for (var i = 0; i < track.clips.numItems; i++) {
            known["id" + track.clips[i].nodeId] = true;
        }
    }

    // 找出本次放置新增的素材片段。
    function collectNew(track, known, item) {
        var output = [];
        for (var i = 0; i < track.clips.numItems; i++) {
            var clip = track.clips[i];
            if (known["id" + clip.nodeId]) continue;
            if (clip.projectItem && clip.projectItem.nodeId === item.nodeId) output.push(clip);
        }
        return output;
    }

    function setClipTime(clip, field, ticks) {
        if (Number(clip[field].ticks) === ticks) return;
        clip[field] = premiereTimeFromTicks(ticks);
        if (Number(clip[field].ticks) !== ticks) fail("placement_failed");
    }

    // 只修改本次新增片段的源入出点，素材箱中的入出点由 Premiere 保持原样。
    function trimPlacement(clip, placement, sourceIn, length) {
        setClipTime(clip, "inPoint", sourceIn);
        setClipTime(clip, "outPoint", sourceIn + length);
        setClipTime(clip, "end", placement + length);
        if (Number(clip.start.ticks) !== placement || Number(clip.inPoint.ticks) !== sourceIn ||
            Number(clip.outPoint.ticks) !== sourceIn + length) fail("placement_failed");
    }

    // 放置素材、应用画面属性，并在失败时撤回新增片段。
    function place(project, sequence, target) {
        checkLayoutFrame(sequence, args.layout_rectangle);
        var frame = Number(sequence.timebase);
        var startTicks = args.placement_seconds == null ? Number(sequence.getPlayerPosition().ticks) :
            secondsToTicks(args.placement_seconds);
        var start = snapToNearestFrame(startTicks, frame);
        var sourceIn = args.start_seconds == null ? null : snapToNearestFrame(secondsToTicks(args.start_seconds), frame);
        var duration = args.duration_seconds == null ? null :
            Math.max(1, nearestFrameIndex(secondsToTicks(args.duration_seconds), frame)) * frame;
        if (args.script_item_id != null) {
            duration = Math.max(frame, snapToNearestFrame(secondsToTicks(args.placement_seconds + args.duration_seconds), frame) - start);
        }
        if (!(frame > 0 && start >= 0 && start + (duration || frame) <= maxTicks)) fail("invalid_time");

        var audioOnly = args.kind === "audio";
        var tracks = audioOnly ? sequence.audioTracks : sequence.videoTracks;
        var trackNumber = audioOnly ? args.audio_track : args.video_track;
        var track = tracks[trackNumber - 1];
        if (!track) fail("track_not_found");
        checkTrack(track, start, start + (duration || frame));
        var item = importMedia(project, args.media_path);
        var primaryRange = sourceRange(item, audioOnly ? 2 : 1);
        var audioRange = args.kind === "video" ? sourceRange(item, 2) : null;
        var primaryLength = primaryRange.end - primaryRange.start;
        var audioLength = audioRange ? audioRange.end - audioRange.start : 0;
        if (!(primaryLength > 0)) fail("unsupported_media");
        if (args.kind !== "image") {
            var available = sourceIn === null ? primaryLength : primaryRange.end - sourceIn;
            if (!(available > 0)) fail("invalid_source_start");
            if (duration !== null && duration > snapToNextFrame(available, frame)) fail("invalid_duration");
            if (sourceIn !== null || duration !== null) duration = Math.min(duration === null ? available : duration, available);
        }
        var insertionEnd = start + snapToNextFrame(Math.max(primaryLength, audioLength, duration || 0), frame);
        if (!(insertionEnd <= maxTicks)) fail("invalid_time");
        checkTrack(track, start, insertionEnd);

        var audioIndex = audioLength > 0 ? args.audio_track - 1 : -1;
        var trackBefore = {};
        var audioBefore = {};
        snapshotTrack(track, trackBefore);
        if (audioIndex >= 0) {
            if (!sequence.audioTracks[audioIndex]) fail("track_not_found");
            // Premiere can place multi-channel audio on additional tracks.
            for (var a = audioIndex; a < sequence.audioTracks.numTracks; a++) {
                var audioTrack = sequence.audioTracks[a];
                checkTrack(audioTrack, start, insertionEnd);
                snapshotTrack(audioTrack, audioBefore);
            }
        }

        // 找出随本次视频放置新增的音频片段。
        function newAudio() {
            var output = [];
            if (audioIndex >= 0) {
                for (var a = audioIndex; a < sequence.audioTracks.numTracks; a++) {
                    var clips = collectNew(sequence.audioTracks[a], audioBefore, item);
                    for (var j = 0; j < clips.length; j++) {
                        output.push({clip: clips[j], index: a + 1});
                    }
                }
            }
            return output;
        }

        try {
            var inserted = audioIndex >= 0 ?
                sequence.overwriteClip(item, String(start), args.video_track - 1, audioIndex) :
                track.overwriteClip(item, String(start));
            if (inserted === false) fail("placement_failed");
            var clip = collectNew(track, trackBefore, item)[0];
            if (!clip || !clip.nodeId || Number(clip.start.ticks) !== start) fail("placement_failed");

            var audio = newAudio();
            if (audioIndex >= 0 && !audio.length) fail("placement_failed");
            if (duration != null) {
                if (args.kind === "image") {
                    setClipTime(clip, "end", start + duration);
                } else {
                    trimPlacement(clip, start, sourceIn === null ? Number(clip.inPoint.ticks) : sourceIn, duration);
                }
                for (var a = audio.length - 1; a >= 0; a--) {
                    var linked = audio[a].clip;
                    var linkedIn = sourceIn === null ? Number(linked.inPoint.ticks) : sourceIn;
                    var linkedDuration = Math.min(duration, Number(linked.outPoint.ticks) - linkedIn);
                    if (linkedDuration > 0) {
                        trimPlacement(linked, start, linkedIn, linkedDuration);
                    } else {
                        if (linked.remove(0, 0) !== 0) fail("rollback_failed");
                        audio.splice(a, 1);
                    }
                }
            }
            var fit = audioOnly ? null : applyElementProperties(clip, args);
            var result = resultFor(target, {clip: clip, index: trackNumber}, audioOnly ? "audio" : "video", audio);
            if (audio.length) result.audio_track = args.audio_track;
            if (fit) result.layout_fit = fit;
            return result;
        } catch (error) {
            var added = collectNew(track, trackBefore, item);
            var addedAudio = newAudio();
            for (var a = 0; a < addedAudio.length; a++) added.push(addedAudio[a].clip);
            try {
                for (var i = 0; i < added.length; i++) {
                    if (added[i].remove(0, 0) !== 0) fail("rollback_failed");
                }
            } catch (removeError) {
                fail("rollback_failed");
            }
            fail(error.code || "placement_failed");
        }
    }

    function adjustmentItems(root) {
        var result = [];
        function collect(bin) {
            for (var i = 0; bin.children && i < bin.children.numItems; i++) {
                var item = bin.children[i];
                if (item.type === ProjectItemType.BIN) collect(item);
                else if (item.isAdjustmentLayer && item.isAdjustmentLayer()) result.push(item);
            }
        }
        collect(root);
        return result;
    }

    function placeAdjustmentLayer(project, sequence, target) {
        var frame = Number(sequence.timebase);
        var start = snapToNearestFrame(secondsToTicks(args.placement_seconds), frame);
        var duration = snapToNearestFrame(secondsToTicks(args.duration_seconds), frame);
        if (args.script_item_id != null) {
            duration = Math.max(frame, snapToNearestFrame(secondsToTicks(args.placement_seconds + args.duration_seconds), frame) - start);
        }
        if (!(frame > 0 && start >= 0 && duration >= frame && start + duration <= maxTicks)) fail("invalid_time");
        var track = sequence.videoTracks[args.video_track - 1];
        if (!track) fail("track_not_found");
        checkTrack(track, start, start + duration);

        var items = adjustmentItems(project.rootItem), item = null;
        if (args.project_item_id != null) {
            for (var i = 0; i < items.length; i++) {
                if (items[i].nodeId === args.project_item_id) item = items[i];
            }
            if (!item) fail("adjustment_layer_not_found");
        } else if (items.length) {
            item = items[0];
        } else {
            try { app.enableQE(); } catch (error) {}
            if (typeof qe === "undefined" || !qe.project || typeof qe.project.newAdjustmentLayer !== "function") {
                fail("adjustment_layer_creation_unavailable");
            }
            try { qe.project.newAdjustmentLayer(); } catch (error) {}
            items = adjustmentItems(project.rootItem);
            if (items.length !== 1) fail("adjustment_layer_creation_unconfirmed");
            item = items[0];
        }

        var range = sourceRange(item, 1), insertionDuration = Math.max(duration, snapToNextFrame(range.end - range.start, frame));
        if (!(range.end > range.start && insertionDuration <= maxTicks)) fail("unsupported_media");
        var placement = start;
        try {
            checkTrack(track, placement, placement + insertionDuration);
        } catch (error) {
            if (error.code !== "track_occupied") throw error;
            // 剪短素材前先放到轨道末尾，避免默认时长覆盖相邻片段。
            for (var i = 0; i < track.clips.numItems; i++) placement = Math.max(placement, Number(track.clips[i].end.ticks));
            for (var i = 0; i < track.transitions.numItems; i++) placement = Math.max(placement, Number(track.transitions[i].end.ticks));
            placement = snapToNextFrame(placement, frame);
        }
        if (!(placement + insertionDuration <= maxTicks)) fail("invalid_time");
        checkTrack(track, placement, placement + insertionDuration);

        var known = {};
        snapshotTrack(track, known);
        try {
            if (track.overwriteClip(item, String(placement)) === false) fail("placement_failed");
            var added = collectNew(track, known, item);
            if (added.length !== 1 || !added[0].isAdjustmentLayer() || Number(added[0].start.ticks) !== placement) fail("placement_failed");
            var clip = added[0];
            trimPlacement(clip, placement, Number(clip.inPoint.ticks), duration);
            if (placement !== start) {
                checkTrack(track, start, start + duration);
                clip.move(premiereTimeFromTicks(start - placement));
            }
            if (Number(clip.start.ticks) !== start || Number(clip.end.ticks) !== start + duration) fail("placement_failed");
            return {project_id: target.project_id, sequence_id: target.sequence_id, project_item_id: item.nodeId,
                clip_id: clip.nodeId, kind: "adjustment_layer", video_track: args.video_track,
                start_ticks: clip.start.ticks, end_ticks: clip.end.ticks,
                start_seconds: clip.start.seconds, end_seconds: clip.end.seconds};
        } catch (error) {
            var added = collectNew(track, known, item);
            try {
                for (var i = added.length - 1; i >= 0; i--) added[i].remove(0, 0);
                if (collectNew(track, known, item).length) fail("rollback_failed");
            } catch (restoreError) {
                fail("rollback_failed");
            }
            fail(error.code || "placement_failed");
        }
    }

    try {
        var scope = resolveClipScope(args);
        var project = scope.project, sequence = scope.sequence, target = scope.target;
        var found = args.clip_id ? findClip(sequence, args.clip_id, args.track_type) : null;
        var clipEdit = typeof editClipOperation === "function";
        var source = found && readSource(found.clip, clipEdit || args.allow_internal ||
            args.operation === "read_clip" || args.operation === "edit_clip_properties" || args.operation === "keyframes");
        if (args.operation === "inspect") {
            if (source) {
                target.source_path = source.source_path;
                target.proxy_path = source.proxy_path;
            }
            return target;
        }
        if (args.operation === "place") return place(project, sequence, target);
        if (args.operation === "place_adjustment_layer") return placeAdjustmentLayer(project, sequence, target);
        if (!source || source.source_path !== args.source_path ||
            (source.proxy_path || null) !== (args.proxy_path || null)) fail("clip_mismatch");
        if (args.operation === "effect_parameters") {
            return {project_id: target.project_id, sequence_id: target.sequence_id, clip_id: args.clip_id,
                track_type: args.track_type, components: readEffectParameters(found.clip, args)};
        }
        if (args.operation === "read_clip" || args.operation === "edit_clip_properties") {
            var fit = null;
            if (args.operation === "edit_clip_properties") {
                if (found.track.isLocked()) fail("track_locked");
                checkLayoutFrame(sequence, args.layout_rectangle);
                fit = applyElementProperties(found.clip, args);
            }
            var info = segment(found, args.track_type);
            info.project_id = target.project_id;
            info.sequence_id = target.sequence_id;
            info.name = found.clip.name;
            info.duration_seconds = found.clip.duration.seconds;
            info.source_path = source.source_path;
            info.proxy_path = source.proxy_path;
            info.speed = found.clip.getSpeed();
            info.reversed = !!found.clip.isSpeedReversed();
            info.properties = args.track_type === "video" ? elementProperties(found.clip) : {};
            if (fit) info.layout_fit = fit;
            return info;
        }
        if (found.track.isLocked()) fail("track_locked");
        if (clipEdit) return editClipOperation(args, target, sequence, found, findClip, readSource, segment);
        if (args.operation === "keyframes") {
            checkLayoutFrame(sequence, args.layout_frame);
            var result = applyElementKeyframes(found.clip, sequence, args);
            result.project_id = target.project_id;
            result.sequence_id = target.sequence_id;
            result.clip_id = args.clip_id;
            result.track_type = args.track_type;
            if (args.property != null) result.property = args.property;
            else {
                result.component_index = args.component_index;
                result.parameter_index = args.parameter_index;
            }
            return result;
        }
        fail("edit_failed");
    } catch (error) {
        return {failure: error.code || "edit_failed", details: error.details || null};
    }
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__"))))
