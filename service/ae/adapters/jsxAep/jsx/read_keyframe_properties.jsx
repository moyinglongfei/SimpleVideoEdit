return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    var layer = targetLayer(comp, args.layer_id), result = [];
    if (args.property_path) {
        walkProperties(targetProperty(layer, args.property_path), args.property_path, collect);
    } else {
        var roots = layerPropertyRoots(layer);
        for (var i = 0; i < roots.length; i++) walkProperties(roots[i].property, roots[i].path, collect);
    }
    return {comp_id: comp.id, layer_id: layer.id, properties: result, snapshot: projectState(project, [comp.id])};

    function collect(property, path) {
        if (!args.property_path && !property.canVaryOverTime) return;
        result.push(propertyDetails(property, path));
    }
});
