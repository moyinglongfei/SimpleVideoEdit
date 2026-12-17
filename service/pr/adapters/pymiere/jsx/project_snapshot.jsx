// 将 Premiere 快照值序列化为 JSON。
function snapshotJSON(value) {
    if (value == null) return "null";
    if (typeof value === "number") return isFinite(value) ? String(value) : "null";
    if (typeof value === "boolean") return String(value);
    if (typeof value === "string") {
        var slash = String.fromCharCode(92), result = '"';
        for (var i = 0; i < value.length; i++) {
            var code = value.charCodeAt(i);
            result += code < 32 || code === 34 || code === 92 ?
                slash + "u" + ("0000" + code.toString(16)).slice(-4) : value.charAt(i);
        }
        return result + '"';
    }
    var fields = [];
    for (var key in value) {
        if (Object.prototype.hasOwnProperty.call(value, key)) {
            fields.push(snapshotJSON(key) + ":" + snapshotJSON(value[key]));
        }
    }
    return "{" + fields.join(",") + "}";
}

// 遍历项目面板，记录素材箱层级和素材项的当前位置。
function projectMedia(project, itemRefs) {
    var bins = {}, items = {};
    function walk(parent, parentId) {
        for (var i = 0; i < parent.children.numItems; i++) {
            var item = parent.children[i];
            if (item.type === ProjectItemType.BIN) {
                bins[item.nodeId] = {name: item.name, parent_bin_id: parentId};
                walk(item, item.nodeId);
            } else if (!item.isSequence()) {
                var adjustment = item.isAdjustmentLayer && item.isAdjustmentLayer();
                var path = adjustment ? null : item.getMediaPath();
                if (adjustment || path) {
                    items[item.nodeId] = {name: item.name, source_path: path, bin_id: parentId};
                    if (adjustment) items[item.nodeId].kind = "adjustment_layer";
                    if (itemRefs) itemRefs[item.nodeId] = item;
                }
            }
        }
    }
    walk(project.rootItem, null);
    return {bins: bins, media_items: items};
}

// 工程快照主入口。收集项目面板、序列、轨道及片段属性。
function projectSnapshot(project) {
    var mediaSizes = {};
    // 读取素材的原始宽高，同一素材只查一次。
    function dimensions(item) {
        if (!item || item.isSequence()) return {};
        var id = "id" + item.nodeId;
        if (mediaSizes[id]) return mediaSizes[id];
        var size = {};
        try {
            var columns = ExtendJSON.parse(item.getProjectColumnsMetadata());
            for (var i = 0; i < columns.length; i++) {
                if (columns[i].ColumnID !== "Column.Intrinsic.VideoInfo") continue;
                var match = String(columns[i].ColumnValue).match(/([0-9]+) *[xX×] *([0-9]+)/);
                if (match) size = {width: Number(match[1]), height: Number(match[2])};
                break;
            }
        } catch (error) {}
        mediaSizes[id] = size;
        return size;
    }
    // 读取指定起止点，同时保留秒数和 ticks。
    function timePair(item, start, end) {
        return {start_seconds: item[start].seconds, end_seconds: item[end].seconds,
                start_ticks: item[start].ticks, end_ticks: item[end].ticks};
    }

    function staticParameter(props, index) {
        try {
            var param = props[index];
            return param && !param.isTimeVarying() ? param.getValue() : null;
        } catch (error) { return null; }
    }

    // 效果保留内部名称及组件顺序。
    function parameters(clip) {
        var result = {effect_ids: {}}, textProps = null, textLayers = 0;
        for (var c = 0; c < clip.components.numItems; c++) {
            var component = clip.components[c], matchName = component.matchName;
            result.effect_ids[c] = matchName || component.displayName || null;
            if (matchName === "AE.ADBE Opacity") {
                result.opacity_percent = staticParameter(component.properties, 0);
            }
            if (matchName === "AE.ADBE Motion") {
                var props = component.properties, pos = staticParameter(props, 0);
                if (pos) result.position = {x: pos[0], y: pos[1]};
                if (props.numItems > 1) result.scale_percent = staticParameter(props, 1);
                if (props.numItems > 2) result.scale_width_percent = staticParameter(props, 2);
                if (props.numItems > 3) result.uniform_scale = staticParameter(props, 3);
                if (props.numItems > 4) result.rotation_degrees = staticParameter(props, 4);
            }
            if (matchName === "AE.ADBE Text") {
                textProps = component.properties;
                textLayers++;
            }
        }
        if (textLayers === 1) {
            var position = staticParameter(textProps, 2), scale = staticParameter(textProps, 3),
                rotation = staticParameter(textProps, 6), opacity = staticParameter(textProps, 7);
            result.text_style = {
                position: position && typeof position[0] === "number" && typeof position[1] === "number" ?
                    {x: position[0], y: position[1]} : null,
                scale_percent: typeof scale === "number" ? scale : null,
                rotation_degrees: typeof rotation === "number" ? rotation : null,
                opacity_percent: typeof opacity === "number" ? opacity : null
            };
        }
        try {
            if (clip.isMGT()) {
                var mgt = clip.getMGTComponent();
                var text = mgt && mgt.properties[0];
                if (text && text.displayName === "Source Text") {
                    var raw = text.getValue();
                    var data = typeof raw === "string" ? ExtendJSON.parse(raw) : null;
                    if (data && typeof data.textEditValue === "string") result.text = data.textEditValue;
                }
            }
        } catch (error) {}
        return result;
    }

    // 根据转场的实际范围查找它覆盖的切点。
    function addTransitions(track, type, number, frame, parts, transitions) {
        if (!track.transitions || !track.transitions.numItems) return;
        var tolerance = frame / 100;
        for (var i = 0; i < track.transitions.numItems; i++) {
            var item = track.transitions[i], start = Number(item.start.ticks), end = Number(item.end.ticks);
            var transition = {transition_id: item.nodeId, track_type: type, track_number: number, name: item.name,
                match_name: item.matchName || null, start_ticks: item.start.ticks, end_ticks: item.end.ticks,
                start_seconds: item.start.seconds, end_seconds: item.end.seconds,
                duration_frames: frame > 0 ? nearestFrameIndex(end - start, frame) : null,
                left_clip_id: null, right_clip_id: null, cut_ticks: null, cut_frame: null};
            for (var j = 1; j < parts.length; j++) {
                var left = parts[j - 1], right = parts[j], cut = Number(left.end_ticks);
                if (cut === Number(right.start_ticks) && cut >= start - tolerance && cut <= end + tolerance &&
                    Number(left.start_ticks) <= start + tolerance && Number(right.end_ticks) >= end - tolerance) {
                    transition.left_clip_id = left.clip_id;
                    transition.right_clip_id = right.clip_id;
                    transition.cut_ticks = left.end_ticks;
                    transition.cut_frame = frame > 0 ? nearestFrameIndex(cut - start, frame) : null;
                    break;
                }
            }
            if (!transition.left_clip_id && !transition.right_clip_id) {
                for (var k = 0; k < parts.length; k++) {
                    var part = parts[k], partStart = Number(part.start_ticks), partEnd = Number(part.end_ticks);
                    if (Math.abs(partEnd - end) < tolerance && partStart <= start + tolerance) {
                        transition.left_clip_id = part.clip_id;
                    } else if (Math.abs(partStart - start) < tolerance && partEnd >= end - tolerance) {
                        transition.right_clip_id = part.clip_id;
                    }
                }
            }
            transitions[type + ":" + number + ":" + (item.nodeId || item.start.ticks + ":" + i)] = transition;
        }
    }

    // 遍历同类轨道并收集片段、音视频链接和转场。
    function addTracks(collection, type, tracks, elements, links, frame, transitions) {
        for (var t = 0; t < collection.numTracks; t++) {
            var track = collection[t];
            var parts = [];
            tracks[type + ":" + (t + 1)] = {name: track.name, locked: track.isLocked(), muted: track.isMuted()};
            for (var k = 0; k < track.clips.numItems; k++) {
                var clip = track.clips[k], item = clip.projectItem;
                var adjustment = type === "video" && clip.isAdjustmentLayer && clip.isAdjustmentLayer();
                var part = timePair(clip, "start", "end");
                var source = timePair(clip, "inPoint", "outPoint");
                var speed = clip.getSpeed(), reversed = clip.isSpeedReversed();
                var maxOut = Number(source.start_ticks) + Number(part.end_ticks) - Number(part.start_ticks);
                if (!reversed && maxOut <= 9007199254740991 && maxOut < Number(source.end_ticks)) {
                    source.end_ticks = String(maxOut);
                    source.end_seconds = ticksToSeconds(maxOut);
                }
                if (speed > 0 && speed !== 1 && Number(source.end_ticks) * speed <= 9007199254740991) {
                    var originalIn = Math.round(Number(source.start_ticks) * speed);
                    var originalOut = Math.round(Number(source.end_ticks) * speed);
                    source.start_ticks = String(originalIn);
                    source.end_ticks = String(originalOut);
                    source.start_seconds = ticksToSeconds(originalIn);
                    source.end_seconds = ticksToSeconds(originalOut);
                }
                part.clip_id = clip.nodeId;
                parts.push(part);
                part.track_type = type;
                part.track_number = t + 1;
                part.source_in_seconds = source.start_seconds;
                part.source_out_seconds = source.end_seconds;
                part.source_in_ticks = source.start_ticks;
                part.source_out_ticks = source.end_ticks;
                var properties = parameters(clip);
                var size = dimensions(item);
                properties.speed = speed;
                properties.reversed = reversed;
                properties.disabled = clip.disabled;
                var segments = {};
                segments[clip.nodeId] = part;
                elements[clip.nodeId] = {
                    element_id: clip.nodeId, name: clip.name, track_type: type, track_number: t + 1,
                    source_item_id: item ? item.nodeId : null,
                    source_path: item && !adjustment && !item.isSequence() ? item.getMediaPath() || null : null,
                    source_width: size.width || null, source_height: size.height || null,
                    is_graphic: clip.isMGT(), is_sequence: item && item.isSequence(), is_adjustment_layer: !!adjustment,
                    properties: properties, segments: segments
                };
                if (type === "video") {
                    try {
                        var linked = clip.getLinkedItems(), ids = [];
                        for (var l = 0; linked && l < linked.numItems; l++) ids.push(linked[l].nodeId);
                        if (ids.length) links[clip.nodeId] = ids;
                    } catch (error) {}
                }
            }
            addTransitions(track, type, t + 1, frame, parts, transitions);
        }
    }

    function sequenceSettings(sequence) {
        var result = {zero_ticks: sequence.zeroPoint};
        try { result.in_ticks = sequence.getInPointAsTime().ticks; } catch (error) {}
        try { result.out_ticks = sequence.getOutPointAsTime().ticks; } catch (error) {}
        try {
            result.work_area_enabled = !!sequence.isWorkAreaEnabled();
            result.work_area_in_ticks = sequence.getWorkAreaInPointAsTime().ticks;
            result.work_area_out_ticks = sequence.getWorkAreaOutPointAsTime().ticks;
        } catch (error) {}
        try {
            var settings = sequence.getSettings(), sampleRate = settings.audioSampleRate;
            result.video_display_format = settings.videoDisplayFormat;
            result.audio_display_format = settings.audioDisplayFormat;
            result.audio_channel_count = settings.audioChannelCount;
            result.audio_channel_type = settings.audioChannelType;
            if (sampleRate && Number(sampleRate.ticks) > 0) {
                result.audio_sample_rate = Math.round(rateFromTicks(Number(sampleRate.ticks)));
            } else if (typeof sampleRate === "number" && sampleRate > 0) {
                result.audio_sample_rate = sampleRate;
            }
        } catch (error) {}
        return result;
    }

    var media = projectMedia(project);
    var result = {project_id: project.documentID, project_path: project.path, sequences: {},
                  bins: media.bins, media_items: media.media_items};
    for (var s = 0; s < project.sequences.numSequences; s++) {
        var sequence = project.sequences[s], elements = {}, tracks = {}, links = {}, transitions = {};
        var frame = Number(sequence.timebase);
        addTracks(sequence.videoTracks, "video", tracks, elements, links, frame, transitions);
        addTracks(sequence.audioTracks, "audio", tracks, elements, links, frame, transitions);
        for (var videoId in links) {
            var video = elements[videoId], linkedIds = links[videoId];
            for (var n = 0; n < linkedIds.length; n++) {
                var audioId = linkedIds[n], audio = elements[audioId];
                if (!audio || audio.track_type !== "audio" || !audio.source_path ||
                    audio.source_path !== video.source_path) continue;
                var audioPart = audio.segments[audioId];
                audioPart.properties = audio.properties;
                if (audio.name !== video.name) audioPart.name = audio.name;
                video.segments[audioId] = audioPart;
                delete elements[audioId];
            }
        }
        result.sequences[sequence.sequenceID] = {
            name: sequence.name, width: sequence.frameSizeHorizontal, height: sequence.frameSizeVertical,
            timebase: sequence.timebase, settings: sequenceSettings(sequence), tracks: tracks, elements: elements
        };
        for (var transitionId in transitions) {
            result.sequences[sequence.sequenceID].transitions = transitions;
            break;
        }
    }
    return result;
}

// 计算工程快照的指纹，用于写入前比较状态。
function snapshotFingerprint(snapshot) {
    var value = snapshotJSON(snapshot);
    var first = 5381, second = 52711;
    for (var i = 0; i < value.length; i++) {
        first = ((first << 5) + first) ^ value.charCodeAt(i);
        second = ((second << 5) + second) ^ value.charCodeAt(value.length - 1 - i);
    }
    return value.length + ":" + first + ":" + second;
}

// 一并返回工程快照和基于该快照计算的指纹。
function snapshotWithFingerprint(project) {
    var snapshot = projectSnapshot(project);
    return {snapshot: snapshot, fingerprint: snapshotFingerprint(snapshot)};
}

