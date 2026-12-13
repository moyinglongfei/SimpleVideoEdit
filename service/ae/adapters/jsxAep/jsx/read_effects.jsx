var installed = app.effects, effects = [];
for (var i = 0; i < installed.length; i++) {
    var effect = installed[i];
    effects.push({match_name: effect.matchName, display_name: effect.displayName, category: effect.category || "",
        effect_version: effect.version == null ? null : String(effect.version)});
}
return {ae_version: app.version, effects: effects};
