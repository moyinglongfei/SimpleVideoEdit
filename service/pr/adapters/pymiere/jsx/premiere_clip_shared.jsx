// 定位 Premiere 片段、检查转场和读取链接状态。
function clipOperationContext(args, target, sequence, found) {
    var ticksPerSecond = 254016000000;
    var audio = args.track_type === "audio";
    var tracks = audio ? sequence.audioTracks : sequence.videoTracks;
    var clip = found.clip;
    var result = {project_id: target.project_id, sequence_id: target.sequence_id,
        clip_id: clip.nodeId, track_type: args.track_type, track_number: found.index};

    function fail(code, details) { throw {code: code, details: details}; }

    function transitionOnTrack(track, start, end, cut, ignored) {
        for (var i = 0; track.transitions && i < track.transitions.numItems; i++) {
            var transition = track.transitions[i];
            var begin = Number(transition.start.ticks), finish = Number(transition.end.ticks);
            if (ignored && ignored[transition.nodeId || i]) continue;
            if ((begin < end && finish > start) || (cut != null && begin <= cut && finish >= cut)) return true;
        }
        return false;
    }

    function qeClip(candidate) {
        try {
            app.enableQE();
            var qeSequence = qe.project.getActiveSequence();
            var qeTrack = audio ? qeSequence.getAudioTrackAt(candidate.index - 1) : qeSequence.getVideoTrackAt(candidate.index - 1);
            var start = Number(candidate.clip.start.ticks), hit = null;
            for (var i = 0; qeTrack && i < qeTrack.numItems; i++) {
                var item = qeTrack.getItemAt(i);
                if (!item || item.type !== "Clip") continue;
                var qeStart = item.start.ticks == null ? Number(item.start.secs) * ticksPerSecond : Number(item.start.ticks);
                if (Math.abs(qeStart - start) < 0.001 * ticksPerSecond) {
                    if (hit) fail("qe_clip_unavailable");
                    hit = item;
                }
            }
            if (hit) return hit;
        } catch (error) {}
        fail("qe_clip_unavailable");
    }

    function clipTimes(item) {
        return [item.start.ticks, item.end.ticks, item.inPoint.ticks, item.outPoint.ticks].join(":");
    }

    function componentNames(item) {
        var list = [];
        for (var i = 0; i < item.components.numItems; i++) {
            var component = item.components[i];
            list.push(ExtendJSON.stringify({name: component.displayName, match_name: component.matchName}));
        }
        return list;
    }

    function onTrack(track, id) {
        for (var i = 0; i < track.clips.numItems; i++) {
            if (track.clips[i].nodeId === id) return track.clips[i];
        }
        return null;
    }

    function linkedState(item, inspect) {
        var links = [], items = item.getLinkedItems ? item.getLinkedItems() : null;
        for (var i = 0; items && i < items.numItems; i++) {
            var linked = items[i];
            if (linked.nodeId === item.nodeId) continue;
            var collection = linked.mediaType === "Audio" ? sequence.audioTracks : sequence.videoTracks;
            for (var t = 0; t < collection.numTracks; t++) {
                if (!onTrack(collection[t], linked.nodeId)) continue;
                if (inspect && (linked.mediaType === "Audio") === audio) fail("clip_move_linked_group");
                links.push([linked.mediaType, t, linked.nodeId, clipTimes(linked)].join(":"));
                break;
            }
        }
        return links.sort().join("|");
    }

    return {ticksPerSecond: ticksPerSecond, audio: audio, tracks: tracks, clip: clip, result: result,
        fail: fail, transitionOnTrack: transitionOnTrack, qeClip: qeClip, clipTimes: clipTimes,
        componentNames: componentNames, onTrack: onTrack, linkedState: linkedState};
}
