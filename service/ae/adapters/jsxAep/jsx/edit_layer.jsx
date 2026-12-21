return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    if (args.operation === "read") {
        if (args.layer_id != null) targetLayer(comp, args.layer_id);
        return {comp_id: comp.id, layer_id: args.layer_id, snapshot: projectState(project, [comp.id])};
    }
    requireLayerEditing(project);
    var layer = targetLayer(comp, args.layer_id), result = {layer_id: args.layer_id};
    var transferring = args.operation === "copy" || args.operation === "move";
    var target = transferring && args.target_comp_id != null ? targetComposition(project, args.target_comp_id) : comp;
    // AE rejects copyToComp for parented layers or linked expressions when an undo group is open.
    var groupUndo = target.id === comp.id;
    if (groupUndo) app.beginUndoGroup("SimpleVideoEdit - Layer");
    try {
        if (transferring) {
            result = transferLayer(layer, comp, target, args.operation === "move");
        } else if (args.operation === "delete") {
            if (layer.locked) failProject("ae_layer_locked");
            layer.remove();
            result.deleted = true;
        } else {
            updateLayer(comp, layer);
        }
    } finally {
        if (groupUndo) app.endUndoGroup();
    }
    return saveLayerResult(project, target, result);

    function transferLayer(layer, source, target, moving) {
        if (moving && layer.locked) failProject("ae_layer_locked");
        if (args.target_index != null && args.target_index > target.numLayers + 1) failProject("ae_layer_index_invalid");
        if (target.id !== source.id && layer instanceof AVLayer && layer.source instanceof CompItem) {
            requireAcyclicNesting(target, layer.source);
        }
        var sourceId = layerId(layer), parentId = layerId(layer.parent), children = [], detached = [], duplicate;
        if (moving) {
            for (var i = 1; i <= source.numLayers; i++) {
                var child = source.layer(i);
                if (layerId(child.parent) === sourceId) children.push(layerId(child));
            }
        }
        try {
            if (target.id === source.id) {
                duplicate = layer.duplicate();
            } else {
                var previousCount = target.numLayers;
                try { layer.copyToComp(target); } finally {
                    if (target.numLayers === previousCount + 1) duplicate = target.layer(1);
                }
                if (!duplicate) failProject("ae_layer_copy_failed");
            }
            var duplicateId = layerId(duplicate);
            if (duplicateId == null || duplicateId === sourceId) failProject("ae_layer_copy_failed");
            if (args.target_index != null && duplicate.index !== args.target_index) {
                var reference = target.layer(args.target_index), locked = duplicate.locked;
                if (locked) duplicate.locked = false;
                if (args.target_index < duplicate.index) duplicate.moveBefore(reference);
                else duplicate.moveAfter(reference);
                if (locked) duplicate.locked = true;
                if (duplicate.index !== args.target_index) failProject("ae_layer_copy_failed");
            }
            if (moving) {
                layer.remove();
                if (findLayer(source, sourceId)) failProject("ae_layer_move_failed");
            }
        } catch (error) {
            if (duplicate && layerId(duplicate) !== sourceId && findLayer(source, sourceId)) {
                try {
                    if (duplicate.locked) duplicate.locked = false;
                    duplicate.remove();
                } catch (rollbackError) {
                    failProject("ae_layer_rollback_failed");
                }
            }
            throw error;
        }
        for (var j = 0; j < children.length; j++) {
            var remaining = findLayer(source, children[j]);
            if (remaining && layerId(remaining.parent) !== sourceId) detached.push(children[j]);
        }
        return {layer_id: duplicateId, source_comp_id: source.id, source_layer_id: sourceId,
            source_parent_layer_id: parentId, moved: moving, detached_child_layer_ids: detached};
    }

    function updateLayer(comp, layer) {
        if (layer.locked && args.locked !== false) failProject("ae_layer_locked");
        if (args.index != null && args.index > comp.numLayers) failProject("ae_layer_index_invalid");
        if (args.audio_enabled != null && (!isAVLayer(layer) || !layer.hasAudio)) {
            failProject("ae_layer_property_unavailable");
        }
        if (args.three_d_layer != null && (!isAVLayer(layer) || typeof layer.threeDLayer !== "boolean")) {
            failProject("ae_layer_property_unavailable");
        }
        var flatten = args.three_d_layer === false && layer.threeDLayer;
        var changeParent = args.hasOwnProperty("parent_layer_id");
        var parent = changeParent && args.parent_layer_id != null ? targetLayer(comp, args.parent_layer_id) : null;
        for (var ancestor = parent; ancestor; ancestor = ancestor.parent) {
            if (layerId(ancestor) === layerId(layer)) failProject("ae_layer_parent_cycle");
        }
        var blend = null;
        if (args.blending_mode != null) {
            if (!isAVLayer(layer) || !layer.hasVideo) failProject("ae_layer_property_unavailable");
            blend = BlendingMode[args.blending_mode.toUpperCase()];
            if (blend == null) failProject("ae_layer_blending_mode_invalid");
        }
        var changeSource = args.hasOwnProperty("track_matte_layer_id");
        var changeMatte = changeSource || args.track_matte_type != null;
        var previousMatte, previousMatteType, matte, matteType;
        if (changeMatte) {
            if (parseFloat(app.version) < 23 || !isAVLayer(layer) || !layer.hasVideo) {
                failProject("ae_track_matte_unavailable");
            }
            previousMatte = layer.trackMatteLayer;
            previousMatteType = layer.trackMatteType;
            matte = changeSource ? (args.track_matte_layer_id == null ? null : targetLayer(comp, args.track_matte_layer_id)) : previousMatte;
            if (!matte && args.track_matte_type != null) failProject("ae_track_matte_required");
            if (matte && (!isAVLayer(matte) || !matte.hasVideo)) failProject("ae_track_matte_unavailable");
            var seenMattes = {};
            for (var node = matte; node; node = node.trackMatteLayer) {
                var nodeId = layerId(node);
                if (nodeId === layerId(layer) || seenMattes[nodeId]) failProject("ae_track_matte_cycle");
                seenMattes[nodeId] = true;
            }
            matteType = args.track_matte_type == null ?
                (trackMatteTypeName(previousMatteType) ? previousMatteType : TrackMatteType.ALPHA) :
                TrackMatteType[args.track_matte_type.toUpperCase()];
        }
        var textWrite;
        if (args.text != null) {
            if (!(layer instanceof TextLayer)) failProject("ae_layer_property_unavailable");
            var text = layer.property("ADBE Text Properties").property("ADBE Text Document");
            if (text.isTimeVarying) failProject("ae_layer_property_animated");
            var document = text.value;
            document.text = args.text;
            textWrite = {property: text, value: document};
        }
        var oldIndex = layer.index, reference = args.index == null ? null : comp.layer(args.index);
        var restore = [];
        try {
            if (layer.locked) setField("locked", false);
            if (args.three_d_layer === true) setThreeD(true);
            var writes = transformWrites(layer, args.transform, flatten ? 2 : null);
            if (textWrite) writes.push(textWrite);
            if (args.stretch_percent != null || args.start_time_seconds != null ||
                    args.in_point_seconds != null || args.out_point_seconds != null) {
                var startTime = layer.startTime, inPoint = layer.inPoint, outPoint = layer.outPoint, stretch = layer.stretch;
                restore.push(function () {
                    if (layer.stretch !== stretch) layer.stretch = stretch;
                    if (layer.startTime !== startTime) layer.startTime = startTime;
                    setLayerRange(layer, inPoint, outPoint);
                });
                if (args.stretch_percent != null) layer.stretch = args.stretch_percent;
                if (args.start_time_seconds != null) layer.startTime = args.start_time_seconds;
                var start = args.in_point_seconds == null ? layer.inPoint : args.in_point_seconds;
                var end = args.out_point_seconds == null ? layer.outPoint : args.out_point_seconds;
                if (start >= end) failProject("ae_layer_range_invalid");
                setLayerRange(layer, start, end);
            }
            if (changeParent && layerId(layer.parent) !== layerId(parent)) {
                var previousParent = layer.parent;
                restore.push(function () { layer.parent = previousParent; });
                layer.parent = parent;
                if (layerId(layer.parent) !== layerId(parent)) failProject("ae_layer_parent_failed");
            }
            for (var i = 0; i < writes.length; i++) setProperty(writes[i]);
            setField("name", args.name);
            setField("enabled", args.enabled);
            setField("solo", args.solo);
            setField("shy", args.shy);
            setField("audioEnabled", args.audio_enabled);
            setField("blendingMode", blend);
            if (blend != null && layer.blendingMode !== blend) failProject("ae_layer_blending_mode_invalid");
            if (changeMatte && (layerId(previousMatte) !== layerId(matte) || matte && previousMatteType !== matteType)) {
                var previousVisibility = previousMatte ? previousMatte.enabled : null;
                var matteVisibility = matte ? matte.enabled : null;
                restore.push(function () {
                    if (previousMatte) layer.setTrackMatte(previousMatte, previousMatteType);
                    else if (trackMatteTypeName(previousMatteType)) layer.setTrackMatte(null, previousMatteType);
                    else layer.trackMatteType = TrackMatteType.NO_TRACK_MATTE;
                    if (previousMatte && previousMatte.enabled !== previousVisibility) previousMatte.enabled = previousVisibility;
                    if (matte && matte.enabled !== matteVisibility) matte.enabled = matteVisibility;
                });
                if (matte) layer.setTrackMatte(matte, matteType);
                else layer.removeTrackMatte();
                if (layerId(layer.trackMatteLayer) !== layerId(matte) || matte && layer.trackMatteType !== matteType) {
                    failProject("ae_track_matte_failed");
                }
            }
            if (reference && args.index !== oldIndex) {
                restore.push(function () {
                    if (layer.index > oldIndex) layer.moveBefore(comp.layer(oldIndex));
                    else if (layer.index < oldIndex) layer.moveAfter(comp.layer(oldIndex));
                });
                if (args.index < oldIndex) layer.moveBefore(reference);
                else layer.moveAfter(reference);
            }
            // Flatten after the other edits because AE discards 3D-only animation.
            if (flatten) setThreeD(false);
            setField("locked", args.locked);
        } catch (error) {
            try {
                for (var j = restore.length - 1; j >= 0; j--) restore[j]();
            } catch (rollbackError) {
                failProject("ae_layer_rollback_failed");
            }
            throw error;
        }

        function setField(field, value) {
            if (value == null || layer[field] === value) return;
            var previous = layer[field];
            restore.push(function () { layer[field] = previous; });
            layer[field] = value;
        }

        function setThreeD(value) {
            setField("threeDLayer", value);
            if (layer.threeDLayer !== value) failProject("ae_layer_property_unavailable");
        }

        function setProperty(write) {
            var property = write.property, previous = property.value;
            restore.push(function () { property.setValue(previous); });
            property.setValue(write.value);
        }
    }
});
