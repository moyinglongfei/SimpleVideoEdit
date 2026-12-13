return projectOperation(function () {
    var file = new File(args.project_path);
    if (!file.exists) failProject("ae_project_not_found");
    if (app.project && sameProjectFile(app.project.file, file)) failProject("ae_project_in_use");
    var deleted = new File(args.deleted_path);
    if (!sameProjectFile(file.parent, deleted.parent) || deleted.exists || !file.rename(deleted.name)) {
        failProject("ae_project_delete_failed");
    }
    return {deleted: true};
});
