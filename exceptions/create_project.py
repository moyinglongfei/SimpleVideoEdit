INVALID_PROJECT_NAME = (422, "请输入有效的 Windows 工程名。")

CREATE_PROJECT_FAILURES = {
    "invalid_project_path": (422, "请指定 projects 下独立目录里的 .prproj 路径。"),
    "project_exists": (409, "目标工程目录已存在，请使用其他工程名。"),
    "project_create_failed": (502, "Premiere Pro 无法创建或激活指定的新项目。请检查目标路径。"),
    "project_directory_failed": (502, "无法创建工程目录。"),
    "project_save_failed": (502, "Premiere Pro 已创建工程，但未找到保存的文件。"),
}
