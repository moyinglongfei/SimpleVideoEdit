return projectOperation(function () {
    var project = args.project_path ? currentProject(args.project_path) : app.project;
    if (!project || (!project.file && !project.numItems && project.dirty === false)) {
        return {project_path: null, closed: true, already_closed: true};
    }
    var file = project.file, recovered = !file, saved = recovered || project.dirty !== false;
    if (recovered) {
        file = new File(args.recovery_path);
        if (file.exists) failProject("ae_project_save_failed");
    }
    if (saved) saveAep(project, file);
    var snapshot = projectState(project);
    if (!project.close(CloseOptions.DO_NOT_SAVE_CHANGES)) failProject("ae_project_close_failed");
    var result = {project_path: snapshot.project_path, closed: true, already_closed: false, recovered: recovered,
        snapshot: snapshot};
    if (saved) result.saved = true;
    return result;
});
