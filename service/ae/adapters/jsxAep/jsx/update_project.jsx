return projectOperation(function () {
    var project = currentProject(args.project_path);
    var destination = args.save_as ? new File(args.save_as) : null;
    if (destination && destination.exists) failProject("ae_project_exists");
    var target = destination || project.file;
    if (!target) failProject("ae_unsaved_project");

    var previousDepth = project.bitsPerChannel;
    var changeDepth = args.bits_per_channel != null && args.bits_per_channel !== previousDepth;
    try {
        if (changeDepth) {
            project.bitsPerChannel = args.bits_per_channel;
            if (project.bitsPerChannel !== args.bits_per_channel) failProject("ae_project_update_failed");
        }
        saveAep(project, target);
    } catch (error) {
        if (changeDepth) {
            try { project.bitsPerChannel = previousDepth; } catch (restoreError) {}
        }
        throw error;
    }
    var result = projectState(project);
    result.saved = true;
    return result;
});
