# 工作间表 `workspaces`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `workspace_id` | `TEXT PRIMARY KEY NOT NULL` | 服务端生成的工作间 UUID。 |
| `pr_project_id` | `TEXT` | 外键关联 `pr_project.project_id`。未选 PR 工程时为 `NULL`。 |
| `ae_project_id` | `TEXT` | 外键关联 `ae_project.project_id`。未选 AE 工程时为 `NULL`。 |
| `created_at` | `TEXT NOT NULL` | 创建时间，UTC ISO 8601，精确到毫秒。 |
| `updated_at` | `TEXT NOT NULL` | 最近一次创建或更新工作间的时间，格式同上。 |
| `is_current` | `INTEGER NOT NULL DEFAULT 0` | `1` 表示当前工作间，`0` 表示其他工作间。部分唯一索引保证至多一条记录为 `1`。 |

两条工程关联可独立修改，删除工程记录时自动清空对应关联。创建或更新工作间时，数据库在同一事务里切换当前项。FastAPI 启动时恢复这条记录。
