return projectOperation(function () {
    var project = currentProject(args.project_path);
    if (!project.file) failProject("ae_unsaved_project");
    var comp = project.items.addComp(args.comp_name, args.width, args.height, args.pixel_aspect,
        args.duration_seconds, args.frame_rate);
    if (!(comp instanceof CompItem)) failProject("ae_composition_create_failed");
    try {
        comp.dropFrame = args.drop_frame;
        if (comp.name !== args.comp_name || comp.width !== args.width || comp.height !== args.height ||
            Math.abs(comp.pixelAspect - args.pixel_aspect) > 0.01 ||
            Math.abs(comp.frameDuration * args.frame_rate - 1) > 0.0001 ||
            Math.abs(comp.duration - args.duration_seconds) > comp.frameDuration + 0.000001 ||
            comp.dropFrame !== args.drop_frame) {
            failProject("ae_composition_settings_mismatch");
        }
        if (!activateComposition(project, comp)) failProject("ae_composition_activation_failed");
    } catch (error) {
        try { comp.remove(); } catch (rollbackError) { failProject("ae_composition_rollback_failed"); }
        throw error;
    }
    saveAep(project, project.file);
    return {composition: compositionState(comp), snapshot: projectState(project), saved: true};
});
