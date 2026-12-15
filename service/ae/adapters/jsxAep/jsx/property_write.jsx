function copyFields(target, data, fields) {
    for (var field in fields) {
        if (fields.hasOwnProperty(field) && data.hasOwnProperty(field)) target[fields[field]] = data[field];
    }
}

function requireBezierPath(property) {
    if (property.propertyType !== PropertyType.PROPERTY || valueType(property) !== "SHAPE"
        || (property.matchName !== "ADBE Mask Shape" && property.matchName !== "ADBE Vector Shape")) {
        failProject("ae_path_property_required");
    }
}

function setShapeFields(shape, value) {
    copyFields(shape, value, {closed: "closed", vertices: "vertices", in_tangents: "inTangents", out_tangents: "outTangents",
        feather_seg_locs: "featherSegLocs", feather_rel_seg_locs: "featherRelSegLocs", feather_radii: "featherRadii",
        feather_interps: "featherInterps", feather_types: "featherTypes", feather_tensions: "featherTensions",
        feather_rel_corner_angles: "featherRelCornerAngles"});
    return shape;
}

function nativePropertyValue(property, value, time) {
    var kind = valueType(property), data;
    if (kind === "TEXT_DOCUMENT") {
        if (typeof value === "string") value = {text: value};
        if (!value || typeof value !== "object" || value instanceof Array) failProject("ae_property_value_invalid");
        data = property.valueAtTime(time, true);
        copyFields(data, value, {text: "text", font: "font", font_size: "fontSize", tracking: "tracking",
            apply_stroke: "applyStroke", stroke_width: "strokeWidth"});
        if (value.hasOwnProperty("fill_color")) {
            data.applyFill = value.fill_color != null;
            if (data.applyFill) data.fillColor = value.fill_color;
        }
        if (value.stroke_color != null) data.strokeColor = value.stroke_color;
        return data;
    }
    if (kind === "SHAPE") {
        if (!value || typeof value !== "object" || value instanceof Array) failProject("ae_property_value_invalid");
        return setShapeFields(property.valueAtTime(time, true), value);
    }
    if (kind === "MARKER") {
        if (typeof value === "string") value = {comment: value};
        if (!value || typeof value !== "object" || value instanceof Array) failProject("ae_property_value_invalid");
        data = new MarkerValue(value.comment || "");
        copyFields(data, value, {chapter: "chapter", url: "url", frame_target: "frameTarget", cue_point_name: "cuePointName",
            event_cue_point: "eventCuePoint", duration: "duration", label: "label", protected_region: "protectedRegion"});
        if (value.parameters) data.setParameters(value.parameters);
        return data;
    }
    if (kind === "CUSTOM_VALUE" || kind === "NO_VALUE" || kind === "UNKNOWN") failProject("ae_property_value_opaque");
    var dimensions = 0;
    if (kind === "COLOR") dimensions = 4;
    else if (/^ThreeD/.test(kind)) dimensions = 3;
    else if (/^TwoD/.test(kind)) dimensions = 2;
    if (!dimensions) {
        if (typeof value === "boolean") return value ? 1 : 0;
        if (typeof value !== "number") failProject("ae_property_value_invalid");
        return value;
    }
    if (!(value instanceof Array)) failProject("ae_property_value_invalid");
    if (kind === "COLOR" && value.length === 3) value = value.concat([1]);
    if (dimensions === 3 && value.length === 2) {
        var depth = property.valueAtTime(time, true)[2];
        if (typeof depth !== "number") depth = property.matchName === "ADBE Scale" ? 100 : 0;
        value = value.concat([depth]);
    }
    if (value.length !== dimensions) failProject("ae_property_value_invalid");
    for (var i = 0; i < value.length; i++) {
        if (typeof value[i] !== "number" || !isFinite(value[i])) failProject("ae_property_value_invalid");
    }
    return value;
}
