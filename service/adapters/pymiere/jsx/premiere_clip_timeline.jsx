// 移动、裁剪、变速、复制和删除单个时间轴片段。
function editClipOperation(args, target, sequence, found, findClip, readSource, segment) {
    var context = clipOperationContext(args, target, sequence, found);
    var ticksPerSecond = context.ticksPerSecond, audio = context.audio, tracks = context.tracks;
    var clip = context.clip, result = context.result, fail = context.fail, transitionOnTrack = context.transitionOnTrack;
    var qeClip = context.qeClip, clipTimes = context.clipTimes, componentNames = context.componentNames;
    var onTrack = context.onTrack, linkedState = context.linkedState;

    var frameTicks = Number(sequence.timebase);
    var toleranceTicks = frameTicks / (audio ? 100 : 10000);
    var initialStart = Number(clip.start.ticks), initialEnd = Number(clip.end.ticks);

    function closeTime(a, b) {
        return Math.abs(Number(a) - Number(b)) < toleranceTicks;
    }

    function checkedEnd(start, length) {
        var end = start + length;
        if (!(frameTicks > 0 && start >= 0 && length > 0 && end <= 9007199254740991)) fail("invalid_time");
        return end;
    }

    function assertRoom(track, start, end, ignore, ignoredTransitions) {
        if (track.isLocked()) fail("track_locked");
        for (var i = 0; i < track.clips.numItems; i++) {
            var other = track.clips[i];
            if (other.nodeId !== ignore && Number(other.start.ticks) < end && Number(other.end.ticks) > start) fail("track_occupied");
        }
        if (transitionOnTrack(track, start, end, null, ignoredTransitions)) fail("track_occupied");
    }

    function readTransitions(track, trackNumber) {
        var states = [], clips = [], tolerance = frameTicks / 100;
        if (!track.transitions || !track.transitions.numItems) return states;
        for (var i = 0; i < track.clips.numItems; i++) {
            var part = track.clips[i];
            clips.push({id: part.nodeId, start: Number(part.start.ticks), end: Number(part.end.ticks)});
        }
        for (var j = 0; j < track.transitions.numItems; j++) {
            var item = track.transitions[j], start = Number(item.start.ticks), end = Number(item.end.ticks);
            var state = {transition_id: item.nodeId || null, track_number: trackNumber, track_type: args.track_type,
                name: item.name, start_seconds: item.start.seconds, end_seconds: item.end.seconds,
                duration_ticks: end - start, left_clip_id: null, right_clip_id: null};
            for (var n = 1; n < clips.length; n++) {
                var left = clips[n - 1], right = clips[n];
                if (Math.abs(left.end - right.start) < tolerance && left.end >= start - tolerance &&
                    left.end <= end + tolerance && left.start <= start + tolerance && right.end >= end - tolerance) {
                    state.left_clip_id = left.id;
                    state.right_clip_id = right.id;
                    break;
                }
            }
            if (!state.left_clip_id) {
                for (var n = 0; n < clips.length; n++) {
                    var owner = clips[n];
                    if (Math.abs(owner.end - end) < tolerance && owner.start <= start + tolerance) {
                        state.left_clip_id = owner.id;
                    }
                    if (Math.abs(owner.start - start) < tolerance && owner.end >= end - tolerance) {
                        state.right_clip_id = owner.id;
                    }
                }
            }
            states.push(state);
        }
        return states;
    }

    function changedTransitions(before, after) {
        var changes = {}, count = 0;
        function sameConnection(left, right) {
            return left.name === right.name && left.left_clip_id === right.left_clip_id &&
                left.right_clip_id === right.right_clip_id;
        }
        for (var i = 0; i < before.length; i++) {
            var original = before[i], current = null, equivalent = false;
            for (var j = 0; j < after.length; j++) {
                var candidate = after[j];
                if (original.transition_id && candidate.transition_id === original.transition_id) current = candidate;
                if (sameConnection(original, candidate) && closeTime(original.duration_ticks, candidate.duration_ticks) &&
                    (original.left_clip_id || original.right_clip_id ||
                     candidate.track_number === original.track_number && candidate.start_seconds === original.start_seconds)) {
                    equivalent = true;
                }
            }
            if (equivalent) continue;
            var change = "removed";
            if (current !== null) change = sameConnection(original, current) ? "duration_changed" : "connection_changed";
            changes[count++] = {change: change, before: original, after: current};
        }
        return count ? changes : null;
    }

    function ownedTransitions(states, clipId) {
        var owned = {};
        for (var i = 0; i < states.length; i++) {
            var transition = states[i];
            if (transition.left_clip_id === clipId || transition.right_clip_id === clipId) {
                owned[transition.transition_id || i] = true;
            }
        }
        return owned;
    }

    function recordTransitionChanges(before, after) {
        var changes = changedTransitions(before, after);
        if (changes) result.transition_changes = changes;
        return changes;
    }

    function asTime(ticks) {
        var time = new Time();
        time.ticks = String(ticks);
        return time;
    }

    function relativeTimecode(ticks) {
        if (!ticks) return "0";
        var formatted = asTime(Math.abs(ticks)).getFormatted(asTime(frameTicks), sequence.videoDisplayFormat);
        if (!/^[0-9]+[:;][0-9]{2}[:;][0-9]{2}[:;][0-9]{2}$/.test(formatted)) fail("clip_timecode_unavailable");
        return (ticks < 0 ? "-" : "") + formatted;
    }

    function trackItems(track) {
        var items = {};
        for (var i = 0; i < track.clips.numItems; i++) items[track.clips[i].nodeId] = track.clips[i];
        return items;
    }

    function shiftedStart(seconds) {
        return initialStart + Math.round((seconds * ticksPerSecond - initialStart) / frameTicks) * frameTicks;
    }

    function setClipRange(item, sourceIn, sourceOut, end) {
        if (!closeTime(item.inPoint.ticks, sourceIn)) item.inPoint = asTime(sourceIn);
        if (!closeTime(item.outPoint.ticks, sourceOut)) item.outPoint = asTime(sourceOut);
        if (!closeTime(item.end.ticks, end)) item.end = asTime(end);
        return closeTime(item.inPoint.ticks, sourceIn) && closeTime(item.outPoint.ticks, sourceOut) &&
            closeTime(item.end.ticks, end) && closeTime(item.start.ticks, initialStart);
    }

    if (args.operation === "delete_clip") {
        try { clip.remove(false, false); } catch (error) {}
        if (onTrack(found.track, result.clip_id)) result.mutation_error = "clip_delete_unconfirmed";
        else result.deleted = true;
        return result;
    }

    if (args.operation === "move_clip" || args.operation === "move_clip_track" || args.operation === "copy_clip") {
        var copying = args.operation === "copy_clip";
        var changingTrack = args.operation === "move_clip_track";
        var targetTrack = args.target_track != null ? args.target_track : found.index;
        var destinationTrack = tracks[targetTrack - 1];
        if (!destinationTrack) fail("track_not_found");
        if (changingTrack) result.previous_track = found.index;
        var newStart = changingTrack ? initialStart : shiftedStart(copying ? args.placement_seconds : args.start_seconds);
        if (!copying && targetTrack === found.index && newStart === initialStart) {
            result.unchanged = true;
            return result;
        }
        var newEnd = checkedEnd(newStart, initialEnd - initialStart);
        var originalTransitions = copying ? [] : readTransitions(found.track, found.index);
        var ignoredTransitions = {};
        if (!copying && targetTrack === found.index) {
            ignoredTransitions = ownedTransitions(originalTransitions, result.clip_id);
        }
        if (!copying && targetTrack !== found.index) originalTransitions = originalTransitions.concat(readTransitions(destinationTrack, targetTrack));
        assertRoom(destinationTrack, newStart, newEnd, copying ? null : result.clip_id, ignoredTransitions);
        var oldTimes = clipTimes(clip), oldNames = componentNames(clip).join("|"), oldLinks = linkedState(clip, changingTrack);
        var oldSourceIn = clip.inPoint.ticks, oldSourceOut = clip.outPoint.ticks;
        var oldSpeed = clip.getSpeed(), oldReverse = clip.isSpeedReversed();
        var beforeItems = copying ? trackItems(destinationTrack) : null;
        var qeItem = qeClip(found), offset = targetTrack - found.index;
        if (typeof qeItem.moveToTrack !== "function") fail("qe_clip_unavailable");
        var shift = relativeTimecode(newStart - initialStart);
        try { qeItem.moveToTrack(audio ? 0 : offset, audio ? offset : 0, shift, copying); } catch (error) {}

        function matches(item) {
            return item && closeTime(item.start.ticks, newStart) && closeTime(item.end.ticks, newEnd) &&
                item.inPoint.ticks === oldSourceIn && item.outPoint.ticks === oldSourceOut &&
                item.getSpeed() === oldSpeed && item.isSpeedReversed() === oldReverse &&
                componentNames(item).join("|") === oldNames;
        }
        if (!copying) {
            var shifted = onTrack(destinationTrack, result.clip_id);
            var currentTransitions = readTransitions(found.track, found.index);
            if (targetTrack !== found.index) currentTransitions = currentTransitions.concat(readTransitions(destinationTrack, targetTrack));
            recordTransitionChanges(originalTransitions, currentTransitions);
            if (matches(shifted) && linkedState(shifted, false) === oldLinks &&
                (targetTrack === found.index || !onTrack(found.track, result.clip_id))) {
                result.track_number = targetTrack;
                result.segment = segment({clip: shifted, index: targetTrack}, args.track_type);
            } else result.mutation_error = "clip_move_unconfirmed";
            return result;
        }
        var afterItems = trackItems(destinationTrack), copies = [];
        for (var id in afterItems) if (!beforeItems[id]) copies.push(afterItems[id]);
        var originalClip = onTrack(found.track, result.clip_id);
        if (copies.length === 1 && matches(copies[0]) && originalClip && clipTimes(originalClip) === oldTimes &&
            linkedState(originalClip, false) === oldLinks) {
            result.source_clip_id = result.clip_id;
            result.clip_id = copies[0].nodeId;
            result.track_number = targetTrack;
            result.segment = segment({clip: copies[0], index: targetTrack}, args.track_type);
            return result;
        }
        if (!copies.length && originalClip && clipTimes(originalClip) === oldTimes) fail("clip_copy_failed");
        result.mutation_error = "clip_copy_unconfirmed";
        return result;
    }

    if (args.operation === "cut_clip") {
        var cutAt = Math.round(args.cut_seconds * ticksPerSecond / frameTicks) * frameTicks;
        if (!(initialStart + toleranceTicks < cutAt && cutAt < initialEnd - toleranceTicks)) fail("invalid_clip_cut");
        if (transitionOnTrack(found.track, cutAt, cutAt, cutAt)) fail("clip_edit_has_transition");
        var beforeCut = trackItems(found.track), media = clip.projectItem;
        var mediaId = media ? media.nodeId : null;
        app.enableQE();
        var cuttingSequence = qe.project.getActiveSequence();
        var cuttingTrack = cuttingSequence && (audio ? cuttingSequence.getAudioTrackAt(found.index - 1) :
            cuttingSequence.getVideoTrackAt(found.index - 1));
        if (!cuttingTrack || typeof cuttingTrack.razor !== "function") fail("qe_clip_unavailable");
        var playhead = sequence.getPlayerPosition().ticks;
        try {
            sequence.setPlayerPosition(String(cutAt));
            if (!closeTime(sequence.getPlayerPosition().ticks, cutAt)) fail("invalid_clip_cut");
            try { cuttingTrack.razor(cuttingSequence.CTI.timecode); } catch (error) {}
        } finally {
            try { sequence.setPlayerPosition(playhead); } catch (error) {}
        }
        var pieces = trackItems(found.track), leftPiece = null, rightPiece = null;
        for (var id in pieces) {
            if (id !== result.clip_id && beforeCut[id]) continue;
            var piece = pieces[id], item = piece.projectItem;
            if ((item ? item.nodeId : null) !== mediaId) continue;
            if (closeTime(piece.start.ticks, initialStart) && closeTime(piece.end.ticks, cutAt)) leftPiece = piece;
            if (closeTime(piece.start.ticks, cutAt) && closeTime(piece.end.ticks, initialEnd)) rightPiece = piece;
        }
        if (!leftPiece || !rightPiece) {
            result.mutation_error = "clip_cut_unconfirmed";
            return result;
        }
        if (args.keep !== "both") {
            var discarded = args.keep === "left" ? rightPiece : leftPiece;
            var discardedId = discarded.nodeId;
            try { discarded.remove(false, false); } catch (error) {}
            if (onTrack(found.track, discardedId)) {
                result.mutation_error = "clip_cut_delete_unconfirmed";
                return result;
            }
            result.deleted_clip_id = discardedId;
        }
        result.left = args.keep === "right" ? null : segment({clip: leftPiece, index: found.index}, args.track_type);
        result.right = args.keep === "left" ? null : segment({clip: rightPiece, index: found.index}, args.track_type);
        return result;
    }

    if (args.operation === "set_clip_speed") {
        var durationOnly = args.source_is_still || clip.isMGT() ||
            (clip.isAdjustmentLayer && clip.isAdjustmentLayer()) ||
            (!args.source_path && (!clip.projectItem || !clip.projectItem.isSequence()));
        var previousSpeed = durationOnly ? 1 : clip.getSpeed(), reversed = !!clip.isSpeedReversed();
        if (previousSpeed === args.speed) {
            result.unchanged = true;
            result.speed = clip.getSpeed();
            if (durationOnly) result.duration_only = true;
            return result;
        }
        if (!(previousSpeed > 0)) fail("invalid_clip_speed");
        var oldLength = initialEnd - initialStart;
        var length = Math.round(oldLength * previousSpeed / args.speed / frameTicks) * frameTicks;
        if (!(length >= frameTicks)) fail("invalid_clip_speed");
        var expectedEnd = checkedEnd(initialStart, length);
        var speedTransitions = readTransitions(found.track, found.index);
        assertRoom(found.track, initialStart, expectedEnd, result.clip_id, ownedTransitions(speedTransitions, result.clip_id));
        if (durationOnly) {
            try { clip.end = asTime(expectedEnd); } catch (error) {}
            recordTransitionChanges(speedTransitions, readTransitions(found.track, found.index));
            if (!closeTime(clip.start.ticks, initialStart) || !closeTime(clip.end.ticks, expectedEnd)) {
                result.mutation_error = "clip_speed_unconfirmed";
                return result;
            }
            result.speed = clip.getSpeed();
            result.requested_speed = args.speed;
            result.duration_only = true;
            result.segment = segment(found, args.track_type);
            return result;
        }
        var oldIn = Number(clip.inPoint.ticks), nativeOut = Number(clip.outPoint.ticks);
        var oldOut = Math.min(nativeOut, oldIn + oldLength);
        if (!(oldIn >= 0 && oldOut > oldIn && oldOut * previousSpeed / args.speed <= 9007199254740991)) {
            fail("invalid_clip_speed");
        }
        var speedItem = qeClip(found), links = linkedState(clip, false);
        if (typeof speedItem.setSpeed !== "function") fail("qe_clip_unavailable");
        var durationCode = relativeTimecode(length), previousDurationCode = relativeTimecode(oldLength);
        try {
            // QE 可能钳制接近素材末尾的片段倍速，先在当前片段上平移源范围，再按新倍速复原素材入出点。
            if (oldIn > 0) {
                if (!setClipRange(clip, 0, oldOut - oldIn, initialEnd)) fail("invalid_clip_speed");
                speedItem = qeClip(found);
            }
            speedItem.setSpeed(args.speed, durationCode, reversed, false, false);
        } catch (error) {}
        var sped = onTrack(found.track, result.clip_id), appliedSpeed = sped && sped.getSpeed();
        if (sped && appliedSpeed > 0 && Math.abs(oldLength * previousSpeed / appliedSpeed - length) < frameTicks &&
            closeTime(sped.start.ticks, initialStart) && !!sped.isSpeedReversed() === reversed) {
            var newIn = Math.round(oldIn * previousSpeed / appliedSpeed);
            var newOut = Math.round(oldOut * previousSpeed / appliedSpeed);
            try {
                if (setClipRange(sped, newIn, newOut, expectedEnd) && linkedState(sped, false) === links) {
                    result.speed = appliedSpeed;
                    result.segment = segment({clip: sped, index: found.index}, args.track_type);
                    recordTransitionChanges(speedTransitions, readTransitions(found.track, found.index));
                    return result;
                }
            } catch (error) {}
        }
        var restored = false;
        try {
            if (sped && sped.getSpeed() !== previousSpeed) {
                var currentLength = Number(sped.end.ticks) - Number(sped.start.ticks);
                if (setClipRange(sped, 0, currentLength, Number(sped.end.ticks))) {
                    qeClip({clip: sped, index: found.index}).setSpeed(previousSpeed, previousDurationCode, reversed, false, false);
                }
            }
            restored = sped && sped.getSpeed() === previousSpeed && !!sped.isSpeedReversed() === reversed &&
                setClipRange(sped, oldIn, nativeOut, initialEnd) && linkedState(sped, false) === links;
        } catch (error) {}
        var transitionChanges = recordTransitionChanges(speedTransitions, readTransitions(found.track, found.index));
        if (restored && !transitionChanges) fail("invalid_clip_speed");
        result.mutation_error = "clip_speed_unconfirmed";
        return result;
    }

    fail("edit_failed");
}
