ExtendJSON.stringify((function (args) {
    try {
        var scope = resolveClipScope(args);
        var found = findClip(scope.sequence, args.clip_id, args.track_type);
        var source = readSource(found.clip, true);
        if (source.source_path !== args.source_path || (source.proxy_path || null) !== (args.proxy_path || null)) {
            return {failure: "clip_mismatch"};
        }
        if (found.track.isLocked()) return {failure: "track_locked"};
        return editClipOperation(args, scope.target, scope.sequence, found, findClip, readSource, segment);
    } catch (error) {
        return {failure: error.code || "edit_failed", details: error.details || null};
    }
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__"))))
