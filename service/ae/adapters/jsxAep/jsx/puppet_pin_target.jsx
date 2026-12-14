return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    requireLayerEditing(project);
    var layer = puppetTarget(comp, args.layer_id), time = puppetBindTime(comp, layer);
    return {width: comp.width, height: comp.height, bounds: puppetBounds(comp, layer, time)};
});

function puppetBounds(comp, layer, time) {
    // Effects may draw pixels beyond sourceRectAtTime.
    var effects = layer.property("ADBE Effect Parade");
    for (var i = 1; layer.effectsActive && i <= effects.numProperties; i++) {
        if (effects.property(i).enabled) return null;
    }
    var previousTime = comp.time;
    try {
        comp.time = time;
        var rect = layer.sourceRectAtTime(time, true);
        if (!(rect.width > 0 && rect.height > 0)) return null;
        var left = rect.left, top = rect.top, right = left + rect.width, bottom = top + rect.height;
        var corners = [
            layer.sourcePointToComp([left, top]), layer.sourcePointToComp([right, top]),
            layer.sourcePointToComp([right, bottom]), layer.sourcePointToComp([left, bottom])
        ];
        left = Infinity; top = Infinity; right = -Infinity; bottom = -Infinity;
        for (var j = 0; j < corners.length; j++) {
            var x = corners[j][0], y = corners[j][1];
            if (!isFinite(x) || !isFinite(y)) return null;
            left = Math.min(left, x); top = Math.min(top, y);
            right = Math.max(right, x); bottom = Math.max(bottom, y);
        }
        left = Math.max(0, left); top = Math.max(0, top);
        right = Math.min(comp.width, right); bottom = Math.min(comp.height, bottom);
        return right > left && bottom > top ? [left, top, right, bottom] : null;
    } catch (error) {
        return null;
    } finally {
        comp.time = previousTime;
    }
}
