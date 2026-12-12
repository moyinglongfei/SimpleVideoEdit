ExtendJSON.stringify((function (args) {
    var project = app.isDocumentOpen() && app.project;
    if (!project || project.documentID !== args.project_id || project.path !== args.project_path) {
        return {failure: "project_mismatch"};
    }
    var sequence = project.activeSequence;
    if (!sequence) return {failure: "no_sequence"};
    if (args.sequence_id && sequence.sequenceID !== args.sequence_id) return {failure: "sequence_mismatch"};

    var previous = String(sequence.getPlayerPosition().ticks);
    var frame = Number(sequence.timebase), end = Number(sequence.end), positions = [];
    for (var i = 0; i < args.requests.length; i++) {
        var ticks = args.requests[i].time_ticks;
        var requested = ticks === null ? Number(previous) : Number(ticks);
        if (!(frame > 0) || !(requested >= 0 && requested < end && requested <= 9007199254740991)) {
            return {failure: "frame_out_of_range", details: {frame_index: i + 1}};
        }
        positions.push(String(Math.floor(requested / frame) * frame));
    }
    var position = String(Math.floor(requested / frame) * frame);
    var qeSequence;
    try {
        app.enableQE();
        qeSequence = qe.project.getActiveSequence();
        if (!qeSequence || !qeSequence.exportFramePNG) return {failure: "frame_export_unavailable"};
    } catch (error) {
        return {failure: "frame_export_unavailable"};
    }

    var moved = false, restored = true, frames = [], failure = null;
    try {
        for (var index = 0; index < positions.length; index++) {
            var position = positions[index];
            if (String(sequence.getPlayerPosition().ticks) !== position) {
                moved = true;
                sequence.setPlayerPosition(position);
            }
            var actual = String(sequence.getPlayerPosition().ticks);
            var timecode = qeSequence.CTI.timecode;
            if (actual !== position || !timecode) {
                failure = "frame_seek_failed";
                break;
            }
            // Python 检查实际写出的 PNG。QE 的返回值无法确认文件是否写出。
            qeSequence.exportFramePNG(timecode, args.requests[index].output_stem);
            frames.push({time_ticks: actual, timecode: timecode});
        }
    } catch (error) {
        failure = "frame_export_failed";
    } finally {
        if (moved) {
            try {
                if (String(sequence.getPlayerPosition().ticks) !== previous) sequence.setPlayerPosition(previous);
                restored = String(sequence.getPlayerPosition().ticks) === previous;
            } catch (error) { restored = false; }
        }
    }
    if (!restored) return {failure: "frame_playhead_restore_failed"};
    if (failure) return {failure: failure, details: {frame_index: frames.length + 1}};
    return {project_id: project.documentID, sequence_id: sequence.sequenceID, frames: frames};
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__"))));
