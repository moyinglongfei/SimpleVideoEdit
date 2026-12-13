return projectOperation(function () {
    var target = new File(args.project_path);
    if (!target.exists) failProject("ae_project_not_found");
    if (app.project && sameProjectFile(app.project.file, target)) return projectState(app.project);
    var previous = prepareProjectSwitch();
    var project = app.open(target);
    if (!project || !sameProjectFile(project.file, target)) failProject("ae_project_open_failed");
    var result = projectState(project);
    if (previous) result.previous_snapshot = previous;
    return result;
});
