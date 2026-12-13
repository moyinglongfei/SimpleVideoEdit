(function () {
    // ExtendJSON 整体序列化数组时只保留 length，逐项编码可保留名称。
    function serializeNames(items) {
        if (!items || typeof items.length !== "number") return null;
        var names = [];
        for (var i = 0; i < items.length; i++) {
            if (typeof items[i] !== "string") return null;
            names.push(ExtendJSON.stringify(items[i]));
        }
        return "[" + names.join(",") + "]";
    }

    try {
        app.enableQE();
        if (typeof qe === "undefined" || !qe.project) {
            return ExtendJSON.stringify({failure: "effect_catalog_unavailable"});
        }
        var project = qe.project;
        var effects = serializeNames(project.getVideoEffectList());
        var transitions = serializeNames(project.getVideoTransitionList());
        if (effects === null || transitions === null) {
            return ExtendJSON.stringify({failure: "effect_catalog_invalid"});
        }
        return '{"premiere_version":' + ExtendJSON.stringify(app.version) +
            ',"video_effects":' + effects + ',"video_transitions":' + transitions + '}';
    } catch (error) {
        return ExtendJSON.stringify({failure: "effect_catalog_unavailable"});
    }
})();
