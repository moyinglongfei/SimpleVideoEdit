ExtendJSON.stringify((function () {
    if (!$._simpleVideoEditWatch) {
        var state = {counter: 0};
        $._simpleVideoEditWatch = state;
        var events = ["onActiveSequenceChanged", "onActiveSequenceTrackItemAdded", "onActiveSequenceTrackItemRemoved",
                      "onActiveSequenceStructureChanged", "onProjectChanged"];
        var changed = function () { state.counter++; };
        for (var i = 0; i < events.length; i++) {
            try { app.bind(events[i], changed); } catch (error) {}
        }
    }
    var project = app.isDocumentOpen() && app.project;
    var sequence = project && project.activeSequence;
    return {
        version: app.version, project_id: project ? project.documentID || null : null,
        project_path: project ? project.path || null : null,
        counter: $._simpleVideoEditWatch.counter,
        active_sequence_id: sequence ? sequence.sequenceID : null,
        active_sequence_name: sequence ? sequence.name : null
    };
})());
