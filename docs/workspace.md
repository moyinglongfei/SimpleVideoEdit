# 工作间表 `workspaces`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `workspace_id` | `TEXT PRIMARY KEY NOT NULL` | 服务端生成的工作间 UUID。 |
| `project_id` | `TEXT` | 关联的 `pr_project.project_id`。空工作间为 `NULL`，删除工程记录后自动解除关联。 |
| `created_at` | `TEXT NOT NULL` | 创建时间，UTC ISO 8601，精确到毫秒。 |
| `updated_at` | `TEXT NOT NULL` | 最近一次创建或更新工作间的时间，格式同上。 |
| `is_current` | `INTEGER NOT NULL DEFAULT 0` | `1` 表示当前工作间，`0` 表示其他工作间。部分唯一索引保证至多一条记录为 `1`。 |

创建或更新工作间时，数据库在同一事务里切换当前项。FastAPI 启动时恢复这条记录。
