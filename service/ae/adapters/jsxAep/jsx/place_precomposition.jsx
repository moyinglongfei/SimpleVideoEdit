return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    var source = targetComposition(project, args.source_comp_id);
    requireLayerEditing(project);
    requireAcyclicNesting(comp, source);
    var end = placementEnd(comp, args, source.duration - args.source_start_seconds), layer;
    app.beginUndoGroup("SimpleVideoEdit - Place Composition");
    try {
        layer = comp.layers.add(source);
        applyPlacement(layer, args, end, args.source_start_seconds);
    } catch (error) {
        try { if (layer) layer.remove(); } catch (rollbackError) { failProject("ae_layer_rollback_failed"); }
        throw error;
    } finally {
        app.endUndoGroup();
    }
    return saveLayerResult(project, comp, {layer_id: layerId(layer), source_comp_id: source.id, placed: true});
});
