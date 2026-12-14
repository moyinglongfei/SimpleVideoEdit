return projectOperation(function () {
    var project = currentProject(args.project_path);
    if (!project.file) failProject("ae_unsaved_project");
    saveAep(project, project.file);
    var result = projectState(project);
    result.saved = true;
    return result;
});
