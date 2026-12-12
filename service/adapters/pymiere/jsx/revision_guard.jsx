(function () {
// __SNAPSHOT_SCRIPT__
    var expected = __EXPECTED_FINGERPRINT__;
    if (expected && (!app.isDocumentOpen() || !app.project ||
        snapshotWithFingerprint(app.project).fingerprint !== expected)) {
        return ExtendJSON.stringify({failure: "project_changed"});
    }
    var result = ExtendJSON.parse(__TOOL_SCRIPT__);
    if (!result.failure) {
        try {
            result._revision_snapshot = snapshotWithFingerprint(app.project).snapshot;
        } catch (error) {}
    }
    return snapshotJSON(result);
})()
