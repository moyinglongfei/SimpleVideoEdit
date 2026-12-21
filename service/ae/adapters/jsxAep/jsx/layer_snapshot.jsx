function footagePath(item) {
    if (item.file) return String(item.file.fsName);
    if (item.footageMissing && item.mainSource instanceof FileSource && item.mainSource.missingFootagePath) {
        return String(item.mainSource.missingFootagePath);
    }
    return null;
}

function layerKind(layer, source) {
    if (layer instanceof TextLayer) return "text";
    if (layer instanceof ShapeLayer) return "shape";
    if (layer instanceof CameraLayer) return "camera";
    if (layer instanceof LightLayer) return "light";
    if (layer.nullLayer) return "null";
    if (layer.adjustmentLayer) return "adjustment_layer";
    if (source instanceof CompItem) return "precomposition";
    if (source instanceof FootageItem) {
        if (source.mainSource instanceof SolidSource) return "solid";
        if (source.mainSource.isStill && source.hasVideo) return "image";
        if (source.hasVideo) return "video";
        if (source.hasAudio) return "audio";
        return "footage";
    }
    return "other";
}

function layerId(layer) {
    return layer && typeof layer.id === "number" ? layer.id : null;
}

function isAVLayer(layer) {
    // ExtendScript checks the concrete class, even for AVLayer subclasses.
    return layer instanceof AVLayer || layer instanceof ShapeLayer || layer instanceof TextLayer;
}

function trackMatteTypeName(type) {
    var names = ["alpha", "alpha_inverted", "luma", "luma_inverted"];
    for (var i = 0; i < names.length; i++) {
        if (type === TrackMatteType[names[i].toUpperCase()]) return names[i];
    }
    return null;
}

function layerMasks(layer) {
    var group = layer.property("ADBE Mask Parade"), result = [];
    for (var i = 1; group && i <= group.numProperties; i++) {
        var mask = group.property(i), property = mask.property("ADBE Mask Shape");
        var path = ["ADBE Mask Parade", i, "ADBE Mask Shape"];
        result.push({index: i, name: mask.name, mode: String(mask.maskMode), inverted: mask.inverted,
            path: {property_path: path, value: property.isTimeVarying ? null : propertyValue(property, property.value)}});
    }
    return result;
}

function staticShapePaths(layer) {
    var group = layer.property("ADBE Root Vectors Group"), result = [];
    if (group) walkProperties(group, ["ADBE Root Vectors Group"], function (property, path) {
        if (property.matchName === "ADBE Vector Shape" && !property.isTimeVarying) {
            result.push({property_path: path, value: propertyValue(property, property.value)});
        }
    });
    return result;
}

function propertyState(property) {
    var value = null;
    if (!property.isTimeVarying) {
        try { value = property.value; } catch (error) {}
    }
    return {value: value, keyframe_count: property.numKeys,
        expression_enabled: property.canSetExpression && property.expressionEnabled};
}

function layerTransform(layer) {
    var transform = layer.property("ADBE Transform Group"), result = {};
    if (!transform) return result;
    var attributes = {
        anchor_point: "ADBE Anchor Point", position: "ADBE Position", scale_percent: "ADBE Scale",
        rotation_degrees: "ADBE Rotate Z", rotation_x_degrees: "ADBE Rotate X", rotation_y_degrees: "ADBE Rotate Y",
        orientation_degrees: "ADBE Orientation", opacity_percent: "ADBE Opacity"
    };
    for (var name in attributes) {
        if (!attributes.hasOwnProperty(name)) continue;
        var property = transform.property(attributes[name]);
        if (!property) continue;
        if (name === "position" && property.dimensionsSeparated) {
            var axes = ["x", "y", "z"];
            var dimensions = property.propertyValueType === PropertyValueType.ThreeD_SPATIAL ? 3 : 2;
            for (var i = 0; i < dimensions; i++) {
                var follower = property.getSeparationFollower(i);
                if (follower) result["position_" + axes[i]] = propertyState(follower);
            }
        } else {
            result[name] = propertyState(property);
        }
    }
    return result;
}

function layerEffects(layer) {
    var group = layer.property("ADBE Effect Parade"), effects = [];
    if (!group) return effects;
    for (var i = 1; i <= group.numProperties; i++) {
        var effect = group.property(i);
        if (!effect) continue;
        var state = {index: i, name: effect.name, match_name: effect.matchName, enabled: effect.enabled, parameters: []};
        walkProperties(effect, [], function (property, path) {
            try {
                if (property.isTimeVarying) return;
                var type = valueType(property);
                if (type === "NO_VALUE") return;
                state.parameters.push({property_path: path, value: type === "CUSTOM_VALUE" || type === "UNKNOWN"
                    ? null : propertyValue(property, property.value)});
            } catch (error) {}
        });
        effects.push(state);
    }
    return effects;
}

function layerState(layer) {
    var av = isAVLayer(layer), source = av ? layer.source : null;
    var matte = av && layer.hasTrackMatte && parseFloat(app.version) >= 23 ? layer.trackMatteLayer : null;
    var result = {layer_id: layerId(layer), index: layer.index, name: layer.name, kind: layerKind(layer, source),
        in_point_seconds: layer.inPoint, out_point_seconds: layer.outPoint, start_time_seconds: layer.startTime,
        stretch_percent: layer.stretch, enabled: layer.enabled, locked: layer.locked, solo: layer.solo, shy: layer.shy,
        parent_layer_id: layerId(layer.parent), parent_layer_index: layer.parent ? layer.parent.index : null,
        track_matte_layer_id: layerId(matte), track_matte_type: matte ? trackMatteTypeName(layer.trackMatteType) : null,
        has_video: layer.hasVideo, has_audio: av ? layer.hasAudio : null, audio_enabled: av ? layer.audioEnabled : null,
        three_d_layer: av ? layer.threeDLayer : null, time_remap_enabled: av ? layer.timeRemapEnabled : null,
        width: av ? layer.width : null, height: av ? layer.height : null,
        blending_mode: av ? String(layer.blendingMode) : null, label: layer.label, comment: layer.comment,
        source: null, transform: layerTransform(layer), effects: layerEffects(layer), animation: layerAnimation(layer),
        masks: layerMasks(layer), shape_paths: staticShapePaths(layer)};
    if (source instanceof CompItem) {
        result.source = {kind: "composition", comp_id: source.id, name: source.name};
    } else if (source instanceof FootageItem) {
        result.source = {kind: "footage", item_id: source.id, name: source.name, path: footagePath(source),
            missing: source.footageMissing};
    }
    if (layer instanceof TextLayer) {
        var text = layer.property("ADBE Text Properties").property("ADBE Text Document");
        result.text = null;
        if (text && !text.isTimeVarying) {
            try {
                var document = text.value;
                result.text = document.text;
                result.text_style = textDocumentStyle(document);
            } catch (error) {}
        }
    }
    return result;
}
