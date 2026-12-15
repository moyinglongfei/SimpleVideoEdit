return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    requireLayerEditing(project);
    var layer = targetLayer(comp, args.layer_id);
    if (layer.locked) failProject("ae_layer_locked");
    var masks = layer.property("ADBE Mask Parade");
    if (!masks || !masks.canAddProperty("ADBE Mask Atom")) failProject("ae_mask_unavailable");
    var mask, index;
    app.beginUndoGroup("SimpleVideoEdit - Place Mask");
    try {
        mask = masks.addProperty("ADBE Mask Atom");
        if (!mask) failProject("ae_mask_unavailable");
        index = mask.propertyIndex;
        if (args.name != null) mask.name = args.name;
        mask.maskMode = MaskMode[args.mask_mode.toUpperCase()];
        mask.inverted = args.inverted;
        var path = mask.property("ADBE Mask Shape");
        path.setValue(setShapeFields(new Shape(), args.path));
    } catch (error) {
        try { if (mask) mask.remove(); } catch (rollbackError) { failProject("ae_layer_rollback_failed"); }
        throw error;
    } finally {
        app.endUndoGroup();
    }
    return saveLayerResult(project, comp, {layer_id: layer.id, mask_index: index,
        property_path: ["ADBE Mask Parade", index, "ADBE Mask Shape"]});
});
