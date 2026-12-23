# 工程素材箱表 `bin`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id` | `TEXT NOT NULL` | 所属 Premiere 工程 ID，关联 `pr_project.project_id`。 |
| `bin_id` | `TEXT NOT NULL` | Premiere 素材箱项目项 ID。 |
| `parent_bin_id` | `TEXT` | 同一工程的父素材箱 ID。顶层素材箱为 `NULL`。 |
| `name` | `TEXT NOT NULL` | Premiere 中的素材箱名称。 |

主键为 `(project_id, bin_id)`，`(project_id, parent_bin_id)` 自引用本表（延迟检查）。素材箱层级对应 Premiere 项目面板中的位置，删除 PR 工程记录时级联清理它的素材箱。

素材通过 `element.pr_project_bins_json` 记录各 PR 工程里的素材箱 ID 列表。当前工程对应空数组时，该素材已关联工程，尚未分配素材箱。

# AE 工程文件夹表 `folder`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id` | `TEXT NOT NULL` | 所属 AE 工程 ID，外键关联 `ae_project.project_id`。 |
| `folder_id` | `INTEGER NOT NULL` | AE 项目面板中的 `FolderItem.id`。 |
| `parent_folder_id` | `INTEGER` | 同一工程内父文件夹的 ID。顶层文件夹为 `NULL`。 |
| `name` | `TEXT NOT NULL` | AE 项目面板中的文件夹名称。 |

主键为 `(project_id, folder_id)`。实时读取 AE 工程时同步文件夹，工程详情通过 `folders` 返回树结构所需的父子 ID。删除 AE 工程记录时同时清理它的文件夹。

素材在各工程的文件夹 ID 列表记录在 `element.ae_projects`。同一文件导入到同一工程的多个文件夹时，素材记录汇总这些 ID。工程对应空数组时表示关联了该工程，当前没有文件夹 ID。详见[素材元素表](project_catalog.md#素材元素表-element)。
