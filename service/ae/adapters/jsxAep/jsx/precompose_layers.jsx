return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    requireLayerEditing(project);
    var indices = [];
    for (var i = 0; i < args.layer_ids.length; i++) {
        var layer = targetLayer(comp, args.layer_ids[i]);
        if (layer.locked) failProject("ae_layer_locked");
        indices.push(layer.index);
    }
    indices.sort(function (a, b) { return a - b; });
    var nested, wrapper;
    app.beginUndoGroup("SimpleVideoEdit - Precompose Layers");
    try {
        nested = comp.layers.precompose(indices, args.comp_name, true);
        if (!(nested instanceof CompItem) || nested.numLayers !== indices.length) failProject("ae_precompose_failed");
        for (var j = 1; j <= comp.numLayers; j++) {
            var candidate = comp.layer(j);
            if (candidate instanceof AVLayer && candidate.source && candidate.source.id === nested.id) {
                wrapper = candidate;
                break;
            }
        }
        if (!wrapper || layerId(wrapper) == null) failProject("ae_precompose_failed");
    } finally {
        app.endUndoGroup();
    }
    return saveLayerResult(project, comp, {layer_id: layerId(wrapper), precomposition_id: nested.id});
});
