function valueType(property) {
    var names = ["NO_VALUE", "ThreeD_SPATIAL", "ThreeD", "TwoD_SPATIAL", "TwoD", "OneD", "COLOR", "CUSTOM_VALUE",
        "MARKER", "LAYER_INDEX", "MASK_INDEX", "SHAPE", "TEXT_DOCUMENT"];
    for (var i = 0; i < names.length; i++) {
        if (property.propertyValueType === PropertyValueType[names[i]]) return names[i];
    }
    return "UNKNOWN";
}

function textJustificationName(value) {
    if (value == null) return null;
    var numeric = Number(value);
    if (numeric === Number(ParagraphJustification.LEFT_JUSTIFY)) return "left";
    if (numeric === Number(ParagraphJustification.CENTER_JUSTIFY)) return "center";
    if (numeric === Number(ParagraphJustification.RIGHT_JUSTIFY)) return "right";
    return null;
}

function textDocumentStyle(value) {
    return {font: value.font, font_size: value.fontSize, fill_color: value.applyFill ? value.fillColor : null,
        tracking: value.tracking, leading: value.autoLeading ? null : value.leading, baseline_shift: value.baselineShift,
        justification: textJustificationName(value.justification),
        apply_stroke: value.applyStroke, stroke_color: value.applyStroke ? value.strokeColor : null,
        stroke_width: value.applyStroke ? value.strokeWidth : null, stroke_over_fill: value.applyStroke ? value.strokeOverFill : null};
}

function propertyValue(property, value) {
    var kind = valueType(property);
    if (kind === "SHAPE") {
        return {closed: value.closed, vertices: value.vertices, in_tangents: value.inTangents, out_tangents: value.outTangents,
            feather_seg_locs: value.featherSegLocs, feather_rel_seg_locs: value.featherRelSegLocs,
            feather_radii: value.featherRadii, feather_interps: value.featherInterps, feather_types: value.featherTypes,
            feather_tensions: value.featherTensions, feather_rel_corner_angles: value.featherRelCornerAngles};
    }
    if (kind === "TEXT_DOCUMENT") {
        var style = textDocumentStyle(value);
        style.text = value.text;
        return style;
    }
    if (kind === "MARKER") {
        return {comment: value.comment, chapter: value.chapter, url: value.url, frame_target: value.frameTarget,
            cue_point_name: value.cuePointName, event_cue_point: value.eventCuePoint, duration: value.duration,
            label: value.label, protected_region: value.protectedRegion, parameters: value.getParameters()};
    }
    if (kind === "CUSTOM_VALUE" || kind === "NO_VALUE" || kind === "UNKNOWN") return null;
    return value;
}

function targetProperty(group, path) {
    for (var i = 0; i < path.length; i++) {
        if (!group || group.propertyType === PropertyType.PROPERTY) failProject("ae_property_not_found");
        group = group.property(path[i]);
    }
    if (!group) failProject("ae_property_not_found");
    return group;
}

function layerPropertyRoots(layer) {
    var roots = [], seen = {};
    for (var i = 1; i <= layer.numProperties; i++) {
        var indexed = layer.property(i);
        if (indexed) {
            roots.push({property: indexed, path: [indexed.matchName || i]});
            seen[indexed.matchName] = true;
        }
    }
    var named = ["ADBE Transform Group", "ADBE Marker", "ADBE Time Remapping", "ADBE Audio Group", "ADBE Text Properties",
        "ADBE Mask Parade", "ADBE Root Vectors Group", "ADBE Material Options Group", "ADBE Geometry Options Group", "ADBE Camera Options Group",
        "ADBE Light Options Group", "ADBE Layer Styles", "ADBE MTrackers", "ADBE Data Group", "ADBE Layer Overrides"];
    for (var j = 0; j < named.length; j++) {
        if (seen[named[j]]) continue;
        var property = layer.property(named[j]);
        if (property) roots.push({property: property, path: [named[j]]});
    }
    return roots;
}

function walkProperties(group, path, visit) {
    if (group.propertyType === PropertyType.PROPERTY) {
        visit(group, path);
        return;
    }
    for (var i = 1; i <= group.numProperties; i++) {
        var child = group.property(i);
        if (child) walkProperties(child, path.concat([i]), visit);
    }
}

function easeState(eases) {
    var result = [];
    for (var i = 0; i < eases.length; i++) result.push({speed: eases[i].speed, influence: eases[i].influence});
    return result;
}

function interpolationName(value) {
    if (value === KeyframeInterpolationType.BEZIER) return "bezier";
    if (value === KeyframeInterpolationType.HOLD) return "hold";
    return "linear";
}

function keyframeState(property, index) {
    var frame = {time_seconds: property.keyTime(index), value: null,
        in_interpolation: interpolationName(property.keyInInterpolationType(index)),
        out_interpolation: interpolationName(property.keyOutInterpolationType(index))};
    try { frame.value = propertyValue(property, property.keyValue(index)); } catch (error) {}
    try {
        frame.in_ease = easeState(property.keyInTemporalEase(index));
        frame.out_ease = easeState(property.keyOutTemporalEase(index));
        frame.temporal_auto_bezier = property.keyTemporalAutoBezier(index);
        frame.temporal_continuous = property.keyTemporalContinuous(index);
    } catch (error) {}
    var type = valueType(property);
    if (type === "TwoD_SPATIAL" || type === "ThreeD_SPATIAL") {
        frame.in_spatial_tangent = property.keyInSpatialTangent(index);
        frame.out_spatial_tangent = property.keyOutSpatialTangent(index);
        frame.spatial_auto_bezier = property.keySpatialAutoBezier(index);
        frame.spatial_continuous = property.keySpatialContinuous(index);
        frame.roving = property.keyRoving(index);
    }
    return frame;
}

function propertyDetails(property, path, includeValue) {
    var type = valueType(property), count = property.numKeys;
    var result = {property_path: path, match_name: property.matchName, name: property.name, value_type: type,
        can_keyframe: property.canVaryOverTime && !(property.isSeparationLeader && property.dimensionsSeparated),
        can_set_value: type !== "CUSTOM_VALUE" && type !== "NO_VALUE" && type !== "UNKNOWN",
        keyframe_count: count, spatial: property.isSpatial,
        expression_enabled: property.canSetExpression && property.expressionEnabled};
    if (property.canSetExpression && property.expression) result.expression = property.expression;
    if (includeValue !== false) {
        result.value = null;
        if (result.can_set_value) {
            try { result.value = propertyValue(property, property.value); } catch (error) {}
        }
    }
    if (count) {
        result.keyframes = [];
        for (var key = 1; key <= count; key++) result.keyframes.push(keyframeState(property, key));
    }
    return result;
}

function layerAnimation(layer) {
    var result = [], roots = layerPropertyRoots(layer);
    for (var i = 0; i < roots.length; i++) {
        walkProperties(roots[i].property, roots[i].path, function (property, path) {
            try {
                if (!property.numKeys && !(property.canSetExpression && property.expression)) return;
                var state = propertyDetails(property, path, false);
                result.push(state);
            } catch (error) {}
        });
    }
    return result;
}
