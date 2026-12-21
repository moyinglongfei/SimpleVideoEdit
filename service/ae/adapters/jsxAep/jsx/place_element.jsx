return projectOperation(function () {
    var project = currentProject(args.project_path), comp = targetComposition(project, args.comp_id);
    requireLayerEditing(project);
    var element = args.element, start = args.placement_seconds, sourceStart = element.source_start_seconds || 0;
    if (start >= comp.duration) failProject("ae_layer_range_invalid");
    var layered = element.import_mode === "layered", previousItems = null;
    var imported = null, layer = null, result;
    app.beginUndoGroup("SimpleVideoEdit - Place Element");
    app.beginSuppressDialogs();
    try {
        var source = null;
        if (element.media_path) {
            var file = new File(element.media_path);
            if (!file.exists) failProject("ae_media_not_found");
            if (layered) {
                previousItems = {};
                for (var i = 1; i <= project.numItems; i++) previousItems[project.item(i).id] = true;
                source = importFile(file, ImportAsType.COMP_CROPPED_LAYERS, "ae_layered_psd_import_failed");
                if (!(source instanceof CompItem) || !source.numLayers) failProject("ae_layered_psd_import_failed");
            } else {
                // 分层导入的 FootageItem 也可能指向同一 PSD 路径。
                if (!/\.psd$/i.test(element.media_path)) {
                    for (var j = 1; j <= project.numItems; j++) {
                        var item = project.item(j);
                        if (item instanceof FootageItem && sameProjectFile(item.file, file) && matchesFootage(item)) {
                            source = item;
                            break;
                        }
                    }
                }
                if (!source) {
                    imported = importFile(file, ImportAsType.FOOTAGE, "ae_media_import_failed");
                    source = imported;
                    if (!(source instanceof FootageItem) || !matchesFootage(source)) failProject("ae_media_kind_mismatch");
                }
            }
        }
        var end = placementEnd(comp, args,
            source && (layered || element.kind !== "image") ? source.duration - sourceStart : null);

        if (source) {
            layer = comp.layers.add(source);
        } else if (element.kind === "text") {
            layer = comp.layers.addText(element.text);
            var text = layer.property("ADBE Text Properties").property("ADBE Text Document"), document = text.value;
            text.setValue(setTextFields(document, element));
            confirmTextJustification(text, element.justification);
        } else if (element.kind === "shape") {
            layer = comp.layers.addShape();
            var vectors = layer.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group").property("ADBE Vectors Group");
            if (element.shape === "triangle") {
                var path = new Shape(), halfWidth = element.width / 2, halfHeight = element.height / 2;
                path.vertices = [[0, -halfHeight], [halfWidth, halfHeight], [-halfWidth, halfHeight]];
                path.inTangents = [[0, 0], [0, 0], [0, 0]];
                path.outTangents = [[0, 0], [0, 0], [0, 0]];
                path.closed = true;
                vectors.addProperty("ADBE Vector Shape - Group").property("ADBE Vector Shape").setValue(path);
            } else {
                var rectangle = element.shape === "rectangle";
                var shape = vectors.addProperty(rectangle ? "ADBE Vector Shape - Rect" : "ADBE Vector Shape - Ellipse");
                shape.property(rectangle ? "ADBE Vector Rect Size" : "ADBE Vector Ellipse Size").setValue([element.width, element.height]);
                if (rectangle) shape.property("ADBE Vector Rect Roundness").setValue(element.roundness);
            }
            if (element.fill_color != null) {
                vectors.addProperty("ADBE Vector Graphic - Fill").property("ADBE Vector Fill Color").setValue(element.fill_color.concat([1]));
            }
            if (element.stroke_color != null || element.stroke_width != null) {
                var stroke = vectors.addProperty("ADBE Vector Graphic - Stroke");
                if (element.stroke_color != null) stroke.property("ADBE Vector Stroke Color").setValue(element.stroke_color.concat([1]));
                if (element.stroke_width != null) stroke.property("ADBE Vector Stroke Width").setValue(element.stroke_width);
                stroke.property("ADBE Vector Stroke Opacity").setValue(element.stroke_opacity_percent);
            }
            if (element.repeater != null) {
                var settings = element.repeater, repeater = vectors.addProperty("ADBE Vector Filter - Repeater");
                repeater.property("ADBE Vector Repeater Copies").setValue(settings.copies);
                repeater.property("ADBE Vector Repeater Offset").setValue(settings.offset);
                var transform = repeater.property("ADBE Vector Repeater Transform");
                var fields = ["anchor_point", "position", "scale_percent", "rotation_degrees", "start_opacity_percent", "end_opacity_percent"];
                for (var r = 0; r < fields.length; r++) {
                    if (settings[fields[r]] != null) transform.property(r + 1).setValue(settings[fields[r]]);
                }
            }
        } else if (element.kind === "null") {
            layer = comp.layers.addNull();
        } else if (element.kind === "camera") {
            layer = comp.layers.addCamera(args.layer_name || "Camera",
                element.point_of_interest || [comp.width / 2, comp.height / 2]);
        } else if (element.kind === "light") {
            layer = comp.layers.addLight(args.layer_name || "Light", [comp.width / 2, comp.height / 2]);
            var lightTypes = {spot: LightType.SPOT, point: LightType.POINT, parallel: LightType.PARALLEL,
                ambient: LightType.AMBIENT};
            layer.lightType = lightTypes[element.light_type];
            var lightOptions = layer.property("ADBE Light Options Group");
            if (element.color) lightOptions.property("ADBE Light Color").setValue(element.color.concat([1]));
            if (element.intensity_percent != null) {
                lightOptions.property("ADBE Light Intensity").setValue(element.intensity_percent);
            }
        } else {
            var adjustment = element.kind === "adjustment_layer";
            layer = comp.layers.addSolid(element.fill_color, args.layer_name || (adjustment ? "Adjustment Layer" : "Solid"),
                comp.width, comp.height, comp.pixelAspect, comp.duration);
            if (adjustment) layer.adjustmentLayer = true;
        }
        applyPlacement(layer, args, end, sourceStart);
        result = {layer_id: layerId(layer), placed: true};
        if (layered) result.precomposition_id = source.id;
    } catch (error) {
        try {
            var generated = layer && !element.media_path && (element.kind === "solid" || element.kind === "adjustment_layer" ||
                element.kind === "null") ? layer.source : null;
            if (layer) layer.remove();
            if (previousItems) removeImportedItems();
            else if (imported) imported.remove();
            if (generated && generated.usedIn.length === 0) generated.remove();
        } catch (rollbackError) {
            failProject("ae_layer_rollback_failed");
        }
        throw error;
    } finally {
        app.endSuppressDialogs(false);
        app.endUndoGroup();
    }
    return saveLayerResult(project, comp, result);

    function importFile(file, mode, failure) {
        try {
            var options = new ImportOptions(file);
            if (!options.canImportAs(mode)) failProject(failure);
            options.importAs = mode;
            return project.importFile(options);
        } catch (error) {
            failProject(failure);
        }
    }

    function removeImportedItems() {
        var roots = [];
        for (var i = 1; i <= project.numItems; i++) {
            var item = project.item(i), parentId = item.parentFolder.id;
            if (!previousItems[item.id] && (parentId === project.rootFolder.id || previousItems[parentId])) roots.push(item);
        }
        for (var j = roots.length - 1; j >= 0; j--) roots[j].remove();
    }

    function matchesFootage(item) {
        if (element.kind === "image") return item.hasVideo && item.mainSource.isStill;
        if (element.kind === "video") return item.hasVideo && !item.mainSource.isStill;
        return item.hasAudio && !item.hasVideo;
    }
});
