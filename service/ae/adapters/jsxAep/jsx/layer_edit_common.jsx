function findLayer(comp, layerIdValue) {
    for (var i = 1; i <= comp.numLayers; i++) {
        var layer = comp.layer(i);
        if (layerId(layer) === layerIdValue) return layer;
    }
    return null;
}

function targetLayer(comp, layerIdValue) {
    var layer = findLayer(comp, layerIdValue);
    if (!layer) failProject("ae_layer_not_found");
    return layer;
}

function requireAcyclicNesting(comp, source) {
    var pending = [source], visited = {};
    while (pending.length) {
        var nested = pending.pop();
        if (nested.id === comp.id) failProject("ae_precomposition_cycle");
        if (visited[nested.id]) continue;
        visited[nested.id] = true;
        for (var i = 1; i <= nested.numLayers; i++) {
            var layer = nested.layer(i);
            if (layer instanceof AVLayer && layer.source instanceof CompItem) pending.push(layer.source);
        }
    }
}

function requireLayerEditing(project) {
    if (!project.file) failProject("ae_unsaved_project");
    if (parseFloat(app.version) < 22) failProject("ae_layer_id_unavailable");
}

function setLayerRange(layer, start, end) {
    if (start >= layer.outPoint) {
        layer.outPoint = end;
        layer.inPoint = start;
    } else {
        layer.inPoint = start;
        layer.outPoint = end;
    }
    if (Math.abs(layer.inPoint - start) > 1e-6 || Math.abs(layer.outPoint - end) > 1e-6) {
        failProject("ae_layer_range_invalid");
    }
}

function placementEnd(comp, args, availableSeconds) {
    var remaining = comp.duration - args.placement_seconds;
    if (availableSeconds != null) remaining = Math.min(remaining, availableSeconds);
    var duration = args.duration_seconds == null ? remaining : args.duration_seconds;
    if (duration <= 0 || duration > remaining + 1e-7) failProject("ae_layer_range_invalid");
    return args.placement_seconds + Math.min(duration, remaining);
}

function applyPlacement(layer, args, end, sourceStart) {
    if (args.layer_name) layer.name = args.layer_name;
    layer.startTime = args.placement_seconds - sourceStart;
    setLayerRange(layer, args.placement_seconds, end);
    var edits = args.transform || {};
    if (args.layout_position) {
        var position = layer.property("ADBE Transform Group").property("ADBE Position").value;
        var is3D = layer instanceof CameraLayer || layer instanceof LightLayer || (isAVLayer(layer) && layer.threeDLayer);
        edits.position = is3D ? args.layout_position.concat([position[2]]) : args.layout_position;
    }
    var writes = transformWrites(layer, edits);
    for (var i = 0; i < writes.length; i++) writes[i].property.setValue(writes[i].value);
    if (layerId(layer) === null) failProject("ae_layer_id_unavailable");
}

function transformWrites(layer, edits, dimensions) {
    var writes = [];
    if (!edits) return writes;
    var group = layer.property("ADBE Transform Group");
    if (dimensions == null) {
        dimensions = layer instanceof CameraLayer || layer instanceof LightLayer ||
            (isAVLayer(layer) && layer.threeDLayer) ? 3 : 2;
    }
    var names = {anchor_point: "ADBE Anchor Point", position: "ADBE Position", scale_percent: "ADBE Scale",
        rotation_degrees: "ADBE Rotate Z", opacity_percent: "ADBE Opacity"};
    for (var field in names) {
        if (!names.hasOwnProperty(field) || edits[field] == null) continue;
        var property = group && group.property(names[field]), value = edits[field];
        if (!property) failProject("ae_layer_property_unavailable");
        var vector = typeof value !== "number";
        if (vector && value.length !== dimensions) failProject("ae_layer_property_unavailable");
        if (field === "position" && property.dimensionsSeparated) {
            for (var axis = 0; axis < dimensions; axis++) {
                var follower = property.getSeparationFollower(axis);
                if (!follower || follower.isTimeVarying) failProject("ae_layer_property_animated");
                writes.push({property: follower, value: value[axis]});
            }
        } else {
            if (property.isTimeVarying) failProject("ae_layer_property_animated");
            if (vector && dimensions === 2 && property.value.length === 3) value = [value[0], value[1], property.value[2]];
            writes.push({property: property, value: value});
        }
    }
    return writes;
}

function saveLayerResult(project, comp, result) {
    result.comp_id = comp.id;
    var detailed = [comp.id];
    if (result.moved && result.source_comp_id !== comp.id) detailed.push(result.source_comp_id);
    if (result.precomposition_id != null) detailed.push(result.precomposition_id);
    return autoSaveAep(project, result, detailed);
}
