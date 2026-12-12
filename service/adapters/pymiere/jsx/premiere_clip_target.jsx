// 按片段 ID 在指定类型的轨道中定位片段和轨号。
function findClip(sequence, id, trackType) {
    var tracks = trackType === "audio" ? sequence.audioTracks : sequence.videoTracks;
    for (var v = 0; v < tracks.numTracks; v++) {
        var track = tracks[v];
        for (var i = 0; i < track.clips.numItems; i++) {
            var clip = track.clips[i];
            if (clip.nodeId === id) return {clip: clip, track: track, index: v + 1};
        }
    }
    throw {code: "clip_not_found"};
}

// 读取片段的原始素材和代理路径。
function readSource(clip, allowInternal) {
    var item = clip.projectItem;
    if (clip.isAdjustmentLayer && clip.isAdjustmentLayer()) return {source_path: null, proxy_path: null};
    if (allowInternal && (!item || item.isSequence())) return {source_path: null, proxy_path: null};
    if (!item || item.isSequence()) throw {code: "unsupported_media"};
    var source = item.getMediaPath();
    var proxy = item.hasProxy() ? item.getProxyPath() : null;
    if (allowInternal && !source && !item.hasProxy()) {
        return {source_path: null, proxy_path: null};
    }
    if (!source || (item.hasProxy() && !proxy)) throw {code: "unsupported_media"};
    return {source_path: source, proxy_path: proxy};
}

// 整理片段的轨道、时间轴起止和源素材入出点。
function segment(found, trackType) {
    var ticksPerSecond = 254016000000, maxTicks = 9007199254740991;
    var clip = found.clip;
    var sourceIn = clip.inPoint;
    var sourceOut = clip.outPoint;
    var inTicks = Number(sourceIn.ticks), outTicks = Number(sourceOut.ticks);
    var speed = clip.getSpeed();
    if (!clip.isSpeedReversed()) {
        outTicks = Math.min(outTicks, inTicks + Number(clip.end.ticks) - Number(clip.start.ticks));
    }
    // 变速后 DOM 的源入出点以当前速度显示，转换回原素材时间。
    if (speed > 0 && outTicks * speed <= maxTicks) {
        inTicks = Math.round(inTicks * speed);
        outTicks = Math.round(outTicks * speed);
    }
    return {
        clip_id: clip.nodeId, track_type: trackType, track_number: found.index,
        start_seconds: clip.start.seconds, end_seconds: clip.end.seconds,
        start_ticks: clip.start.ticks, end_ticks: clip.end.ticks,
        source_in_seconds: inTicks / ticksPerSecond, source_out_seconds: outTicks / ticksPerSecond,
        source_in_ticks: String(inTicks), source_out_ticks: String(outTicks)
    };
}

function resolveClipScope(args) {
    var project = app.isDocumentOpen() && app.project;
    if (!project || !project.path) throw {code: "no_project"};
    if ((args.project_id && args.project_id !== project.documentID) ||
        (args.project_path && args.project_path !== project.path)) throw {code: "project_mismatch"};
    var sequence = project.activeSequence;
    if (!sequence) throw {code: "no_sequence"};
    if (args.sequence_id && args.sequence_id !== sequence.sequenceID) throw {code: "sequence_mismatch"};

    var target = {project_id: project.documentID, project_path: project.path, sequence_id: sequence.sequenceID};
    return {project: project, sequence: sequence, target: target};
}
