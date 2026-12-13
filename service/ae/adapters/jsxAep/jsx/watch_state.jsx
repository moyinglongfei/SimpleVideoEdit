var project = app.project;
return {project_path: project && project.file ? String(project.file.fsName) : null,
    revision: project ? project.revision : null};
