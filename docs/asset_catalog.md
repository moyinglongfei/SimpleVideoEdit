# 工程素材箱表 `project_bins`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id` | `TEXT NOT NULL` | 所属工程 ID。 |
| `bin_id` | `TEXT NOT NULL` | Premiere 素材箱项目项 ID。 |
| `parent_bin_id` | `TEXT` | 同一工程的父素材箱 ID。顶层素材箱为 `NULL`。 |
| `name` | `TEXT NOT NULL` | Premiere 中的素材箱名称。 |

主键为 `(project_id, bin_id)`。素材箱层级对应 Premiere 项目面板中的位置。

元素通过 `project_bins_json` 记录按工程划分的素材箱 ID 列表。当前工程对应空数组时，该素材未分配素材箱。
