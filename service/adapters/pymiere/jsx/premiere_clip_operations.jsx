// 执行结构编辑，再从标准 DOM 核对片段、效果和转场。
function editClipOperation(args, target, sequence, found, findClip, readSource, segment) {
    var context = clipOperationContext(args, target, sequence, found);
    var ticksPerSecond = context.ticksPerSecond, audio = context.audio;
    var clip = context.clip, result = context.result, fail = context.fail, transitionOnTrack = context.transitionOnTrack;
    var qeClip = context.qeClip, clipTimes = context.clipTimes, componentNames = context.componentNames;
    var onTrack = context.onTrack;

    if (args.operation === "add_clip_effect") {
        var item = qeClip(found);
        var addEffect = audio ? item.addAudioEffect : item.addVideoEffect;
        if (typeof addEffect !== "function") fail("qe_clip_unavailable");
        var effect = audio ? qe.project.getAudioEffectByName(args.effect_name) : qe.project.getVideoEffectByName(args.effect_name);
        if (!effect || !effect.name) fail("clip_effect_not_found");
        var before = componentNames(clip);
        try {
            if (audio) item.addAudioEffect(effect);
            else item.addVideoEffect(effect);
        } catch (error) {}
        var edited = onTrack(found.track, clip.nodeId);
        if (!edited || edited.components.numItems !== before.length + 1 ||
            before.join("|") !== componentNames(edited).slice(0, before.length).join("|")) {
            result.mutation_error = "clip_effect_unconfirmed";
            return result;
        }
        var component = edited.components[before.length];
        result.component_index = before.length;
        result.effect_name = component.displayName;
        result.component_match_name = component.matchName;
        return result;
    }

    function timecode(frames, frameTicks) {
        var fps = Math.round(ticksPerSecond / frameTicks), seconds = Math.floor(frames / fps);
        function pad(n) { return n < 10 ? "0" + n : String(n); }
        return pad(Math.floor(seconds / 3600)) + ":" + pad(Math.floor(seconds / 60) % 60) + ":" +
            pad(seconds % 60) + ":" + pad(frames % fps);
    }

    function missingHandle(item, outgoing, required, stillAsset, frame) {
        if (!required || stillAsset) return 0;
        var mediaType = audio ? 2 : 1;
        var upper = outgoing !== !!item.isSpeedReversed();
        var boundary = upper ? item.projectItem.getOutPoint(mediaType) : item.projectItem.getInPoint(mediaType);
        var edge = upper ? item.outPoint : item.inPoint;
        if (!boundary) return required;
        var available = upper ? Number(boundary.ticks) - Number(edge.ticks) : Number(edge.ticks) - Number(boundary.ticks);
        var speed = item.getSpeed();
        if (!isFinite(available) || !(speed > 0)) return required;
        return Math.max(0, required - Math.floor(Math.max(0, available) / (frame * speed)));
    }

    function transitionObjects(track) {
        var entries = {};
        for (var i = 0; track.transitions && i < track.transitions.numItems; i++) {
            var item = track.transitions[i];
            entries[item.nodeId] = item;
        }
        return entries;
    }

    function transitionPositions(entries) {
        var positions = {};
        for (var id in entries) positions[id] = [entries[id].name, entries[id].start.ticks, entries[id].end.ticks].join(":");
        return positions;
    }

    var right = findClip(sequence, args.right_clip_id, args.track_type), incoming = right.clip;
    var source = readSource(incoming, true);
    if (source.source_path !== args.right_source_path || (source.proxy_path || null) !== (args.right_proxy_path || null)) {
        fail("clip_mismatch");
    }
    var cut = Number(clip.end.ticks), frame = Number(sequence.timebase);
    if (right.index !== found.index || cut !== Number(incoming.start.ticks) || !(frame > 0)) fail("transition_clips_not_adjacent");
    var beforeFrames = args.cut_frame, afterFrames = args.duration_frames - beforeFrames;
    var expectedStart = cut - beforeFrames * frame, expectedEnd = cut + afterFrames * frame;
    if (!(expectedStart >= Number(clip.start.ticks) && expectedEnd <= Number(incoming.end.ticks) &&
        expectedEnd <= 9007199254740991)) fail("transition_outside_clips");
    if (transitionOnTrack(found.track, expectedStart, expectedEnd, cut)) fail("track_occupied");
    var missingLeft = missingHandle(clip, true, afterFrames, args.left_is_still, frame);
    var missingRight = missingHandle(incoming, false, beforeFrames, args.right_is_still, frame);
    if (missingLeft || missingRight) fail("transition_insufficient_handles", {left_missing_frames: missingLeft, right_missing_frames: missingRight});

    var incomingQE = qeClip(right);
    if (typeof incomingQE.addTransition !== "function") fail("qe_clip_unavailable");
    var transition = audio ? qe.project.getAudioTransitionByName(args.effect_name) : qe.project.getVideoTransitionByName(args.effect_name);
    if (!transition || !transition.name) fail("transition_not_found");
    var original = transitionPositions(transitionObjects(found.track));
    var leftTimes = clipTimes(clip), rightTimes = clipTimes(incoming);
    var ratio = beforeFrames / args.duration_frames;
    try { incomingQE.addTransition(transition, true, timecode(args.duration_frames, frame), "0", ratio, false, true); }
    catch (error) {}
    var current = transitionObjects(found.track), additions = [];
    for (var id in current) if (!original[id]) additions.push(current[id]);
    var tolerance = frame / (audio ? 100 : 10000);
    function correctSpan(item) {
        return Math.abs(Number(item.start.ticks) - expectedStart) < tolerance &&
            Math.abs(Number(item.end.ticks) - expectedEnd) < tolerance;
    }
    function originalsIntact(entries) {
        var positions = transitionPositions(entries);
        for (var id in original) if (original[id] !== positions[id]) return false;
        return clipTimes(clip) === leftTimes && clipTimes(incoming) === rightTimes;
    }

    if (additions.length === 1 && originalsIntact(current)) {
        var applied = additions[0], transitionId = applied.nodeId;
        // QE 的对齐比例可能少算一帧，用标准 DOM 命中精确的起止 ticks。
        if (!correctSpan(applied)) {
            try {
                var startTime = new Time(), endTime = new Time();
                startTime.ticks = String(expectedStart);
                endTime.ticks = String(expectedEnd);
                if (Number(applied.end.ticks) <= expectedStart) applied.end = endTime;
                applied.start = startTime;
                applied.end = endTime;
            } catch (error) {}
        }
        current = transitionObjects(found.track);
        applied = current[transitionId];
        if (applied && (applied.name === transition.name || applied.name === args.effect_name) &&
            correctSpan(applied) && originalsIntact(current)) {
            result.transition = {transition_id: transitionId, name: applied.name, left_clip_id: clip.nodeId,
                right_clip_id: incoming.nodeId, cut_ticks: String(cut), cut_frame: beforeFrames,
                duration_frames: args.duration_frames, start_ticks: applied.start.ticks, end_ticks: applied.end.ticks};
            return result;
        }
    }

    // 仅撤回这次新出现的转场，避免影响轨道上原有的转场。
    current = transitionObjects(found.track);
    for (var id in current) {
        if (!original[id]) {
            try { current[id].remove(false, false); } catch (error) {}
        }
    }
    current = transitionObjects(found.track);
    for (var id in current) {
        if (!original[id]) {
            result.mutation_error = "transition_rollback_unconfirmed";
            return result;
        }
    }
    if (originalsIntact(current)) fail("transition_placement_failed");
    result.mutation_error = "transition_rollback_unconfirmed";
    return result;
}
