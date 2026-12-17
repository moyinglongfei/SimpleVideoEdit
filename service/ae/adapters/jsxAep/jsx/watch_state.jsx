var project = app.project;
var comp = project && project.activeItem;
var activeComp = comp instanceof CompItem;
return {project_path: project && project.file ? String(project.file.fsName) : null,
    revision: project ? project.revision : null,
    active_comp_id: activeComp ? comp.id : null,
    active_comp_name: activeComp ? comp.name : null};
