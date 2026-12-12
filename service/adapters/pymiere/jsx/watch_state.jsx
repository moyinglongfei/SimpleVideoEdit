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
    return project && project.path ?
        {version: app.version, project_id: project.documentID, project_path: project.path,
         counter: $._simpleVideoEditWatch.counter} : null;
})());
