ExtendJSON.stringify((function (args) {
    var project = app.isDocumentOpen() && app.project;
    if (!project || project.documentID !== args.project_id || project.path !== args.project_path) {
        return {failure: "project_mismatch"};
    }

    var active = project.activeSequence;
    if (!active || active.sequenceID !== args.sequence_id) {
        var sequences = project.sequences;
        var target = null;
        for (var i = 0; i < sequences.numSequences; i++) {
            if (sequences[i].sequenceID === args.sequence_id) {
                target = sequences[i];
                break;
            }
        }
        if (!target) return {failure: "sequence_not_found"};

        try { project.openSequence(target.sequenceID); } catch (error) {}
        active = project.activeSequence;
        if (!active || active.sequenceID !== target.sequenceID) {
            return {failure: "sequence_activation_failed"};
        }
    }
    return {project_id: project.documentID, active_sequence_id: active.sequenceID, sequence_name: active.name};
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__"))));
