return projectOperation(function () {
    var project = currentProject(args.project_path);
    var comp = project.itemByID(args.comp_id);
    if (!activateComposition(project, comp)) failProject("ae_composition_activation_failed");
    return {composition: compositionState(comp), snapshot: projectState(project, [comp.id])};
});
