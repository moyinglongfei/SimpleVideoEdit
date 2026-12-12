(function (args) {
// __SNAPSHOT_SCRIPT__
    var project = app.isDocumentOpen() && app.project;
    if (!project || project.documentID !== args.project_id || project.path !== args.project_path) {
        return '{"failure":"project_mismatch"}';
    }
    if (args.media_only) return snapshotJSON({snapshot: projectMedia(project)});
    var result = snapshotWithFingerprint(project);
    result.active_sequence_id = project.activeSequence ? project.activeSequence.sequenceID : null;
    if (args.include_clip_sources && project.activeSequence) {
        var sequence = project.activeSequence;
        result.clip_sources = {};
        function recordSources(tracks, type) {
            for (var t = 0; t < tracks.numTracks; t++) {
                var clips = tracks[t].clips;
                for (var i = 0; i < clips.numItems; i++) {
                    try {
                        var clip = clips[i], item = clip.projectItem;
                        if (!item) continue;
                        var key = type + ":" + clip.nodeId;
                        if (item.isSequence()) {
                            result.clip_sources[key] = {source_path: null, proxy_path: null, internal: true};
                            continue;
                        }
                        var path = item.getMediaPath(), hasProxy = item.hasProxy();
                        var proxy = hasProxy ? item.getProxyPath() : null;
                        if (path && (!hasProxy || proxy)) {
                            result.clip_sources[key] = {source_path: path, proxy_path: proxy};
                        }
                    } catch (error) {}
                }
            }
        }
        recordSources(sequence.videoTracks, "video");
        recordSources(sequence.audioTracks, "audio");
    }
    return snapshotJSON(result);
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__")));
