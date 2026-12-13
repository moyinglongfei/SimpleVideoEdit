var startup = Folder.startup, documents = Folder.myDocuments;
return {directories: [startup.fsName + "/Presets", startup.parent.fsName + "/Presets",
    documents.fsName + "/Adobe/After Effects " + parseFloat(app.version) + "/User Presets",
    documents.fsName + "/Adobe/After Effects " + parseInt(app.version, 10) + ".0/User Presets"]};
