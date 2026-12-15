return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    requireLayerEditing(project);
    var original = puppetTarget(comp, args.layer_id), preset = new File(args.preset_path);
    if (!preset.exists) failProject("ae_preset_not_found");
    if (comp.width !== args.width || comp.height !== args.height) failProject("ae_project_changed");
    var start = Math.max(0, original.inPoint), end = Math.min(comp.duration, original.outPoint);
    if (end <= start) failProject("ae_layer_range_invalid");

    var selected = comp.selectedLayers, time = comp.time, name = original.name;
    var duplicate, nested, square, wrapper, result, replaced = false;
    app.beginUndoGroup("SimpleVideoEdit - Puppet Pins");
    try {
        duplicate = original.duplicate();
        nested = comp.layers.precompose([duplicate.index], name, true);
        if (!(nested instanceof CompItem) || nested.numLayers !== 1) failProject("ae_precompose_failed");
        for (var i = 1; i <= comp.numLayers; i++) {
            var candidate = comp.layer(i);
            if (candidate instanceof AVLayer && candidate.source && candidate.source.id === nested.id) {
                wrapper = candidate;
                break;
            }
        }
        if (!wrapper || layerId(wrapper) === null) failProject("ae_precompose_failed");
        nested.name = name;
        nested.parentFolder = comp.parentFolder;
        var inner = nested.layer(1);
        inner.name = name;
        inner.enabled = true;
        inner.solo = false;
        if (original.hasAudio) {
            inner.audioEnabled = true;
        }
        var offset = args.binding_offset, side = args.binding_size;
        if (comp.width !== side || comp.height !== side) {
            nested.name = name + " - Source";
            square = project.items.addComp(name, side, side, nested.pixelAspect, nested.duration, nested.frameRate);
            square.parentFolder = comp.parentFolder;
            var framed = square.layers.add(nested), center = [comp.width / 2, comp.height / 2];
            framed.startTime = 0;
            setLayerRange(framed, 0, nested.duration);
            var frameCenter = [center[0] + offset[0], center[1] + offset[1]];
            var framedTransform = framed.property("ADBE Transform Group");
            framedTransform.property("ADBE Anchor Point").setValue(center);
            framedTransform.property("ADBE Position").setValue(frameCenter);
            wrapper.replaceSource(square, false);
            var wrapperTransform = wrapper.property("ADBE Transform Group");
            wrapperTransform.property("ADBE Anchor Point").setValue(frameCenter);
            wrapperTransform.property("ADBE Position").setValue(center);
        }
        if (wrapper.width !== side || wrapper.height !== side) failProject("ae_puppet_binding_failed");
        wrapper.name = name;
        wrapper.enabled = original.enabled;
        wrapper.solo = original.solo;
        wrapper.shy = original.shy;
        wrapper.label = original.label;
        if (original.hasAudio) wrapper.audioEnabled = original.audioEnabled;
        setLayerRange(wrapper, start, end);
        wrapper.moveBefore(original);

        for (i = 1; i <= comp.numLayers; i++) comp.layer(i).selected = comp.layer(i).id === wrapper.id;
        if (comp.selectedLayers.length !== 1 || comp.selectedLayers[0].id !== wrapper.id) {
            failProject("ae_preset_selection_failed");
        }
        comp.time = puppetBindTime(comp, original);
        wrapper.applyPreset(preset);
        result = puppetResult(wrapper, args.positions, args.expansion, offset);
        result.layer_id = wrapper.id;
        result.source_layer_id = inner.id;
        result.source_comp_id = nested.id;
        result.replaced_layer_id = original.id;
        result.precomposition_id = (square || nested).id;
        result.mesh_bounds = args.mesh_bounds;
        result.binding_offset = offset;
        original.remove();
        replaced = true;
    } finally {
        try {
            if (!replaced) {
                if (wrapper) wrapper.remove();
                if (square) square.remove();
                if (nested) nested.remove();
                else if (duplicate) duplicate.remove();
            }
            comp.time = time;
            if (replaced) wrapper.selected = false;
            for (var j = 0; j < selected.length; j++) {
                if (!isValid(selected[j])) {
                    if (replaced) wrapper.selected = true;
                } else selected[j].selected = true;
            }
        } finally {
            app.endUndoGroup();
        }
    }
    return saveLayerResult(project, comp, result);
});

function puppetResult(layer, positions, expansion, offset) {
    var effect = layer.property("ADBE Effect Parade").property("ADBE FreePin3");
    if (!effect) failProject("ae_puppet_binding_failed");
    var meshes = effect.property("ADBE FreePin3 ARAP Group").property("ADBE FreePin3 Mesh Group");
    if (!meshes || meshes.numProperties !== 1) failProject("ae_puppet_binding_failed");
    var mesh = meshes.property(1), pins = mesh.property("ADBE FreePin3 PosPins"), actual = [];
    // Changing Expansion makes AE rebuild the solver for the patched rest mesh.
    mesh.property("ADBE FreePin3 Mesh Expansion").setValue(expansion);
    if (!pins || pins.numProperties !== positions.length
        || Math.abs(mesh.property("ADBE FreePin3 Mesh Expansion").value - expansion) > 0.01) {
        failProject("ae_puppet_binding_failed");
    }
    for (var i = 1; i <= pins.numProperties; i++) {
        var pin = pins.property(i), point = pin.property("ADBE FreePin3 PosPin Position");
        var position = positions[i - 1], value = point.value;
        var desired = [position[0] + offset[0], position[1] + offset[1]];
        var actualPosition = layer.sourcePointToComp(value);
        if (pin.property("ADBE FreePin3 PosPin Type").value !== 1
            || Math.abs(value[0] - desired[0]) > 0.05 || Math.abs(value[1] - desired[1]) > 0.05
            || Math.abs(actualPosition[0] - position[0]) > 0.05 || Math.abs(actualPosition[1] - position[1]) > 0.05) {
            failProject("ae_puppet_binding_failed");
        }
        actual.push({name: pin.name, position: actualPosition, precomposition_position: value,
            property_path: ["ADBE Effect Parade", effect.propertyIndex, "ADBE FreePin3 ARAP Group",
                "ADBE FreePin3 Mesh Group", 1, "ADBE FreePin3 PosPins", pin.propertyIndex, "ADBE FreePin3 PosPin Position"]});
    }
    return {effect_index: effect.propertyIndex, pin_count: actual.length, pins: actual, mesh_expansion: expansion,
        width: layer.width, height: layer.height};
}
