return projectOperation(function () {
    var project = currentProject(args.project_path);
    if (!project.file) failProject("ae_unsaved_project");
    saveAep(project, project.file);
    var result = projectState(project, args.comp_ids);
    result.saved = true;
    return result;
});
