ExtendJSON.stringify((function (args) {
    var project = app.isDocumentOpen() && app.project;
    if (!project || project.documentID !== args.project_id || project.path !== args.project_path) {
        return {failure: "project_mismatch"};
    }
    var sequence = null;
    if (args.sequence_id) {
        for (var i = 0; i < project.sequences.numSequences; i++) {
            if (project.sequences[i].sequenceID === args.sequence_id) {
                sequence = project.sequences[i];
                break;
            }
        }
        if (!sequence) return {failure: "sequence_mismatch"};
    } else {
        sequence = project.activeSequence;
        if (!sequence) return {failure: "no_sequence"};
    }
    if (args.work_area === 2 && !sequence.isWorkAreaEnabled()) return {failure: "export_work_area_disabled"};
    if (args.work_area === 1 && !(Number(sequence.getOutPoint()) > Number(sequence.getInPoint()))) {
        return {failure: "export_in_out_invalid"};
    }
    var preset = new File(args.preset_path), output = new File(args.output_path);
    if (!preset.exists) return {failure: "export_preset_invalid"};
    if (output.exists) return {failure: "export_output_exists"};
    try {
        var extension = sequence.getExportFileExtension(preset.fsName);
        if (!extension) return {failure: "export_preset_invalid"};
        var actualExtension = String(output.name).split(".").pop().toLowerCase();
        extension = String(extension).replace(/^\./, "").toLowerCase();
        if (actualExtension !== extension) return {failure: "export_extension_mismatch", details: {expected_extension: extension}};
        var status = sequence.exportAsMediaDirect(output.fsName, preset.fsName, args.work_area);
        if (status === false) return {failure: "sequence_export_failed"};
    } catch (error) {
        return {failure: "sequence_export_failed"};
    }
    return {exported: true, project_id: project.documentID, sequence_id: sequence.sequenceID};
})(ExtendJSON.parse(decodeURIComponent("__TOOL_ARGUMENTS__"))));
