function puppetTarget(comp, id) {
    var layer = targetLayer(comp, id);
    if (layer.locked) failProject("ae_layer_locked");
    if (!layer.hasVideo || layer.nullLayer || layer.adjustmentLayer
        || layer.threeDLayer || (layer.source instanceof CompItem && layer.collapseTransformation)
        || layer.guideLayer || layer.parent
        || layer.hasTrackMatte || layer.isTrackMatte || layer.blendingMode !== BlendingMode.NORMAL
        || layer.preserveTransparency) failProject("ae_puppet_layer_unsupported");
    for (var i = 1; i <= comp.numLayers; i++) {
        var parent = comp.layer(i).parent;
        if (parent && parent.id === id) failProject("ae_puppet_layer_unsupported");
    }
    if (layer.property("ADBE Effect Parade").property("ADBE FreePin3")) failProject("ae_puppet_already_applied");
    return layer;
}

function puppetBindTime(comp, layer) {
    return Math.max(0, Math.min(layer.inPoint, comp.duration - comp.frameDuration));
}
