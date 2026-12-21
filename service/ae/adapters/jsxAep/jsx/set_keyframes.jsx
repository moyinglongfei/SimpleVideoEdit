return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    requireLayerEditing(project);
    var layer = targetLayer(comp, args.layer_id), property = null, enabledRemap = false, before, result;
    if (layer.locked) failProject("ae_layer_locked");
    app.beginUndoGroup("SimpleVideoEdit - Keyframes");
    try {
        if (args.enable_time_remap && !layer.timeRemapEnabled) {
            if (!(layer instanceof AVLayer) || !layer.canSetTimeRemapEnabled) failProject("ae_time_remap_unavailable");
            layer.timeRemapEnabled = true;
            enabledRemap = true;
        }
        property = targetProperty(layer, args.property_path);
        if (args.shape_path_only) requireBezierPath(property);
        if (property.propertyType !== PropertyType.PROPERTY || !property.canVaryOverTime ||
                (property.isSeparationLeader && property.dimensionsSeparated)) failProject("ae_property_not_keyframable");
        if (property.canSetExpression && property.expressionEnabled) failProject("ae_property_expression_active");
        var frames = args.keyframes, plans = [], i;
        before = captureKeys(property);
        for (i = 0; i < frames.length; i++) {
            var frame = frames[i], hasValue = frame.hasOwnProperty("value");
            if (frame.time_seconds > comp.duration + 1e-6) failProject("ae_keyframe_time_invalid");
            var value = hasValue ? nativePropertyValue(property, frame.value, frame.time_seconds) : null;
            if (!hasValue && args.replace_existing && !keyAt(property, frame.time_seconds)) {
                try {
                    value = property.valueAtTime(frame.time_seconds, true);
                    hasValue = true;
                } catch (error) {
                    failProject("ae_property_value_opaque");
                }
            }
            var segment = frame.segment;
            if (segment && !args.replace_existing) {
                for (var j = 0; j < before.keys.length; j++) {
                    var oldTime = before.keys[j].state.time_seconds;
                    if (oldTime > frame.time_seconds + 1e-6 && oldTime < frames[i + 1].time_seconds - 1e-6) {
                        failProject("ae_curve_has_intermediate_keys");
                    }
                }
            }
            plans.push({frame: frame, value: value, hasValue: hasValue, segment: segment});
        }
        before.writing = true;
        for (i = 0; i < plans.length; i++) {
            var plan = plans[i];
            var index = keyAt(property, plan.frame.time_seconds);
            if (!index) index = property.addKey(plan.frame.time_seconds);
            if (plan.hasValue) {
                property.setValueAtKey(index, plan.value);
                if (valueType(property) === "TEXT_DOCUMENT" && plan.frame.value && typeof plan.frame.value === "object") {
                    confirmTextJustification(property, plan.frame.value.justification, index);
                }
            }
            plan.input = plan.output = plan.frame.interpolation || null;
            plan.inEase = plan.frame.in_ease;
            plan.outEase = plan.frame.out_ease;
        }
        if (args.replace_existing) {
            var keepTimes = [];
            for (i = 0; i < frames.length; i++) keepTimes.push(frames[i].time_seconds);
            removeOtherKeys(property, keepTimes);
        }
        for (i = 0; i + 1 < plans.length; i++) {
            if (plans[i].segment) applySegment(property, plans[i], plans[i + 1]);
        }
        for (i = 0; i < plans.length; i++) {
            var change = plans[i];
            var target = keyAt(property, change.frame.time_seconds);
            if (!target) failProject("ae_keyframe_time_invalid");
            applyKeyStyle(property, target, change.input, change.output, change.inEase, change.outEase);
        }
        result = propertyDetails(property, args.property_path);
    } catch (error) {
        try {
            if (enabledRemap) layer.timeRemapEnabled = false;
            else if (before && before.writing) restoreKeys(property, before);
        } catch (rollbackError) {
            failProject("ae_layer_rollback_failed");
        }
        throw error;
    } finally {
        app.endUndoGroup();
    }
    if (args.shape_path_only) {
        return saveLayerResult(project, comp, {layer_id: layer.id, path_property: result, action: "edit_path"});
    }
    return saveLayerResult(project, comp, {layer_id: layer.id, keyframe_property: result, action: "ae_add_keyframes"});

    function keyAt(property, time) {
        if (!property.numKeys) return 0;
        var index = property.nearestKeyIndex(time);
        return Math.abs(property.keyTime(index) - time) <= 1e-6 ? index : 0;
    }

    function captureKeys(property) {
        var result = {keys: [], writing: false};
        for (var i = 1; i <= property.numKeys; i++) {
            var entry = {state: keyframeState(property, i)};
            try { entry.raw = property.keyValue(i); } catch (error) {}
            result.keys.push(entry);
        }
        if (!result.keys.length) {
            try { result.value = property.value; } catch (error) {}
        }
        return result;
    }

    function restoreKeys(property, before) {
        var keepTimes = [];
        for (var i = 0; i < before.keys.length; i++) {
            var entry = before.keys[i], time = entry.state.time_seconds;
            var index = keyAt(property, time) || property.addKey(time);
            if (entry.raw !== undefined) property.setValueAtKey(index, entry.raw);
            keepTimes.push(time);
        }
        removeOtherKeys(property, keepTimes);
        if (!before.keys.length && before.value !== undefined) property.setValue(before.value);
        for (var k = 0; k < before.keys.length; k++) {
            var state = before.keys[k].state;
            var index = keyAt(property, state.time_seconds);
            applyKeyStyle(property, index, state.in_interpolation, state.out_interpolation,
                state.in_interpolation === "bezier" ? state.in_ease : null, state.out_interpolation === "bezier" ? state.out_ease : null);
            if (state.in_interpolation === "bezier" && state.out_interpolation === "bezier") {
                property.setTemporalContinuousAtKey(index, state.temporal_continuous === true);
                property.setTemporalAutoBezierAtKey(index, state.temporal_auto_bezier === true);
            }
            if (state.in_spatial_tangent) {
                property.setSpatialTangentsAtKey(index, state.in_spatial_tangent, state.out_spatial_tangent);
                property.setSpatialContinuousAtKey(index, state.spatial_continuous);
                property.setSpatialAutoBezierAtKey(index, state.spatial_auto_bezier);
                if (state.roving) property.setRovingAtKey(index, true);
            }
        }
    }

    function removeOtherKeys(property, times) {
        var keep = {};
        for (var i = 0; i < times.length; i++) keep[keyAt(property, times[i])] = true;
        for (var key = property.numKeys; key > 0; key--) {
            if (!keep[key]) property.removeKey(key);
        }
    }

    function interpolation(value) {
        if (value === "bezier") return KeyframeInterpolationType.BEZIER;
        if (value === "hold") return KeyframeInterpolationType.HOLD;
        return KeyframeInterpolationType.LINEAR;
    }

    function makeEase(value, count) {
        var items = value instanceof Array ? value : [value], result = [];
        if (items.length !== 1 && items.length !== count) failProject("ae_keyframe_ease_invalid");
        for (var i = 0; i < count; i++) {
            var item = items[items.length === 1 ? 0 : i];
            result.push(new KeyframeEase(item.speed, item.influence));
        }
        return result;
    }

    function applyKeyStyle(property, index, input, output, inEase, outEase) {
        if (!input && !output && !inEase && !outEase) return;
        var inType = input ? interpolation(input) : property.keyInInterpolationType(index);
        var outType = output ? interpolation(output) : property.keyOutInterpolationType(index);
        if (inEase) inType = KeyframeInterpolationType.BEZIER;
        if (outEase) outType = KeyframeInterpolationType.BEZIER;
        if (!property.isInterpolationTypeValid(inType) || !property.isInterpolationTypeValid(outType)) {
            failProject("ae_keyframe_ease_invalid");
        }
        property.setInterpolationTypeAtKey(index, inType, outType);
        if (inEase || outEase) {
            if (inType === KeyframeInterpolationType.BEZIER && outType === KeyframeInterpolationType.BEZIER) {
                property.setTemporalAutoBezierAtKey(index, false);
                property.setTemporalContinuousAtKey(index, false);
            }
            var inputs = property.keyInTemporalEase(index), outputs = property.keyOutTemporalEase(index);
            property.setTemporalEaseAtKey(index, inEase ? makeEase(inEase, inputs.length) : inputs,
                outEase ? makeEase(outEase, outputs.length) : outputs);
            if (property.keyInInterpolationType(index) !== inType || property.keyOutInterpolationType(index) !== outType) {
                property.setInterpolationTypeAtKey(index, inType, outType);
            }
        }
    }

    function applySegment(property, left, right) {
        var segment = left.segment;
        if (segment.interpolation) {
            if (left.outEase || right.inEase) failProject("ae_keyframe_ease_invalid");
            left.output = right.input = segment.interpolation;
            return;
        }
        var curve = segment.curve, interval = right.frame.time_seconds - left.frame.time_seconds;
        var a = property.keyValue(keyAt(property, left.frame.time_seconds));
        var b = property.keyValue(keyAt(property, right.frame.time_seconds));
        var changes = [], kind = valueType(property);
        if (typeof a === "number" && typeof b === "number") {
            if (kind === "LAYER_INDEX" || kind === "MASK_INDEX") failProject("ae_keyframe_ease_invalid");
            changes = [b - a];
        } else if (a instanceof Array && b instanceof Array) {
            for (var i = 0; i < a.length; i++) changes.push(b[i] - a[i]);
            if (property.isSpatial || kind === "COLOR") {
                var squared = 0;
                for (var j = 0; j < changes.length; j++) squared += changes[j] * changes[j];
                changes = [Math.sqrt(squared)];
            }
        } else {
            failProject("ae_keyframe_ease_invalid");
        }
        var outgoing = [], incoming = [];
        for (var k = 0; k < changes.length; k++) {
            outgoing.push({speed: changes[k] * curve.y1 / (curve.x1 * interval), influence: Math.max(0.1, curve.x1 * 100)});
            incoming.push({speed: changes[k] * (1 - curve.y2) / ((1 - curve.x2) * interval),
                influence: Math.max(0.1, (1 - curve.x2) * 100)});
        }
        if (!left.outEase) left.outEase = outgoing;
        if (!right.inEase) right.inEase = incoming;
    }
});
