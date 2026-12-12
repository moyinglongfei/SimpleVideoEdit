(function () {
// __SNAPSHOT_SCRIPT__
    if (!app.isDocumentOpen() || !app.project ||
        snapshotWithFingerprint(app.project).fingerprint !== __EXPECTED_FINGERPRINT__) {
        return ExtendJSON.stringify({failure: "project_changed"});
    }
    return (__TOOL_SCRIPT__);
})()
