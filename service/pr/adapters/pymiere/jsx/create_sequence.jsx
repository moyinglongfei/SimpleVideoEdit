// JSX 主入口。按预设创建序列，并核查实际应用的参数。
ExtendJSON.stringify((function (args) {
    var project = app.isDocumentOpen() && app.project;
    if (!project) {
        return { failure: "no_project" };
    }
    if (project.documentID !== args.project_id || project.path !== args.project_path) {
        return { failure: "project_mismatch" };
    }
    if (typeof project.newSequence !== "function") {
        return { failure: "sequence_api_unavailable" };
    }

    var sequence = project.newSequence(args.sequence_name, new File(args.preset_path).fsName);
    if (!sequence || !sequence.sequenceID) {
        return { failure: "sequence_create_failed" };
    }

    // 创建后的校验失败时移除本次创建的序列。
    function rollback(failure) {
        try {
            if (project.deleteSequence(sequence)) {
                return { failure: failure };
            }
        } catch (error) {
            return { failure: "sequence_rollback_failed" };
        }
        return { failure: "sequence_rollback_failed" };
    }

    var settings = sequence.getSettings();
    if (sequence.name !== args.sequence_name || settings.videoFrameWidth !== args.width ||
        settings.videoFrameHeight !== args.height || settings.videoFrameRate.ticks !== args.frame_ticks ||
        settings.videoDisplayFormat !== args.time_display || settings.audioSampleRate.ticks !== args.sample_ticks ||
        sequence.videoTracks.numTracks !== args.video_tracks || sequence.audioTracks.numTracks !== args.audio_tracks) {
        return rollback("sequence_settings_mismatch");
    }

    if ((!project.activeSequence || project.activeSequence.sequenceID !== sequence.sequenceID) &&
        !project.openSequence(sequence.sequenceID)) {
        return rollback("sequence_create_failed");
    }
    return {
        project_path: project.path,
        project_id: project.documentID,
        sequence_name: sequence.name,
        sequence_id: sequence.sequenceID,
        width: settings.videoFrameWidth,
        height: settings.videoFrameHeight,
        frame_rate: args.frame_rate,
        video_tracks: sequence.videoTracks.numTracks,
        audio_tracks: sequence.audioTracks.numTracks,
        audio_sample_rate: args.audio_sample_rate,
        drop_frame: args.drop_frame
    };
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__"))))
