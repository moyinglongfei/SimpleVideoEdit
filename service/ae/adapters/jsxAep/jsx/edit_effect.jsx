return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    var layer = targetLayer(comp, args.layer_id), group = layer.property("ADBE Effect Parade");
    if (!group) failProject("ae_effect_unavailable");
    var operation = args.operation, effect;
    if (args.effect_index != null) {
        effect = group.property(args.effect_index);
        if (!effect || (args.match_name && effect.matchName !== args.match_name)) failProject("ae_effect_instance_not_found");
    }
    if (operation === "read") {
        var effects = [];
        if (effect) effects.push(effectState(effect));
        else for (var i = 1; i <= group.numProperties; i++) effects.push(effectState(group.property(i)));
        return {comp_id: comp.id, layer_id: layer.id, effect_instances: effects, snapshot: projectState(project, [comp.id])};
    }
    requireLayerEditing(project);
    if (layer.locked) failProject("ae_layer_locked");
    var result = {layer_id: layer.id, action: operation + "_effect"};
    app.beginUndoGroup("SimpleVideoEdit - Effect");
    try {
        if (operation === "add") {
            if (!group.canAddProperty(args.match_name)) failProject("ae_effect_unavailable");
            effect = group.addProperty(args.match_name);
            result.effect_instance = effectState(effect);
        } else if (operation === "delete") {
            effect.remove();
            result.effect_deleted = true;
            result.effect_index = args.effect_index;
        } else {
            updateEffect(effect);
            result.effect_instance = effectState(effect);
        }
    } finally {
        app.endUndoGroup();
    }
    return saveLayerResult(project, comp, result);

    function effectState(effect) {
        var result = {index: effect.propertyIndex, name: effect.name, match_name: effect.matchName,
            enabled: effect.enabled, parameters: []};
        walkProperties(effect, ["ADBE Effect Parade", effect.propertyIndex], function (property, path) {
            var state = propertyDetails(property, path);
            state.parameter_path = path.slice(2);
            result.parameters.push(state);
        });
        return result;
    }

    function updateEffect(effect) {
        var edits = [], previousEnabled = effect.enabled;
        for (var i = 0; i < args.parameters.length; i++) {
            var input = args.parameters[i], target = targetProperty(effect, input.property_path);
            if (target.propertyType !== PropertyType.PROPERTY) failProject("ae_property_not_found");
            if (target.isTimeVarying) failProject("ae_layer_property_animated");
            edits.push({property: target, previous: target.value, next: nativePropertyValue(target, input.value, comp.time)});
        }
        if (args.enabled != null && !effect.canSetEnabled) failProject("ae_effect_unavailable");
        var applied = 0;
        try {
            for (; applied < edits.length; applied++) edits[applied].property.setValue(edits[applied].next);
            if (args.enabled != null) effect.enabled = args.enabled;
        } catch (error) {
            try {
                for (var j = Math.min(applied, edits.length - 1); j >= 0; j--) edits[j].property.setValue(edits[j].previous);
                if (effect.enabled !== previousEnabled) effect.enabled = previousEnabled;
            } catch (rollbackError) {
                failProject("ae_layer_rollback_failed");
            }
            throw error;
        }
    }
});
