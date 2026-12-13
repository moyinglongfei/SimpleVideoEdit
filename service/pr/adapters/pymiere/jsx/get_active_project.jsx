ExtendJSON.stringify((function () {
    var project = app.isDocumentOpen() && app.project;
    return project ? {project_id: project.documentID, project_path: project.path} : null;
})());
