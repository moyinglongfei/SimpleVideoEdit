return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    requireLayerEditing(project);
    var layer = targetLayer(comp, args.layer_id);
    if (layer.locked) failProject("ae_layer_locked");
    var property = targetProperty(layer, args.property_path);
    requireBezierPath(property);
    if (property.canSetExpression && property.expressionEnabled) failProject("ae_property_expression_active");
    if (property.isTimeVarying) failProject("ae_layer_property_animated");
    app.beginUndoGroup("SimpleVideoEdit - Edit Path");
    try {
        property.setValue(nativePropertyValue(property, args.path, comp.time));
    } finally {
        app.endUndoGroup();
    }
    return saveLayerResult(project, comp, {layer_id: layer.id, path_property: propertyDetails(property, args.property_path)});
});
