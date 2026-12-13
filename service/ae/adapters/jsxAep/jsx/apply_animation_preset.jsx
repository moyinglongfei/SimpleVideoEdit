return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    requireLayerEditing(project);
    var layer = targetLayer(comp, args.layer_id), preset = new File(args.preset_path);
    if (layer.locked) failProject("ae_layer_locked");
    if (!preset.exists) failProject("ae_preset_not_found");
    if (args.time_seconds != null && args.time_seconds >= comp.duration) failProject("ae_keyframe_time_invalid");
    var time = comp.time, selection = [], index;
    for (index = 1; index <= comp.numLayers; index++) {
        selection.push({layer: comp.layer(index), selected: comp.layer(index).selected});
    }
    app.beginUndoGroup("SimpleVideoEdit - Animation Preset");
    try {
        for (index = 0; index < selection.length; index++) {
            var entry = selection[index];
            entry.layer.selected = layerId(entry.layer) === args.layer_id;
        }
        if (comp.selectedLayers.length !== 1 || layerId(comp.selectedLayers[0]) !== args.layer_id) {
            failProject("ae_preset_selection_failed");
        }
        if (args.time_seconds != null) comp.time = args.time_seconds;
        layer.applyPreset(preset);
    } finally {
        try {
            comp.time = time;
            for (index = 0; index < selection.length; index++) selection[index].layer.selected = selection[index].selected;
        } finally {
            app.endUndoGroup();
        }
    }
    return saveLayerResult(project, comp, {layer_id: layer.id, preset_path: args.preset_path, applied: true});
});
