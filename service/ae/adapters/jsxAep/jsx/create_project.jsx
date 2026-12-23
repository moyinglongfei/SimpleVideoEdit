return projectOperation(function () {
    var target = new File(args.project_path);
    if (target.exists) failProject("ae_project_exists");
    var previous = prepareProjectSwitch();
    var project = app.project;
    if (!project || project.file || project.numItems || project.dirty !== false) {
        if (project) project.close(CloseOptions.DO_NOT_SAVE_CHANGES);
        project = app.newProject() || app.project;
    }
    if (!project) failProject("ae_project_create_failed");
    saveAep(project, target);
    var result = projectState(project);
    result.saved = true;
    if (previous) result.previous_snapshot = previous;
    return result;
});
