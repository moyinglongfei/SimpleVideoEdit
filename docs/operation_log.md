# 操作记录表 `operation_log`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `id` | `INTEGER PRIMARY KEY` | 操作记录 ID。 |
| `action` | `TEXT NOT NULL` | 操作名称，工具调用记录注册的工具名。 |
| `project_path` | `TEXT` | 目标工程绝对路径。尚未确认目标时为 `NULL`。 |
| `arguments_json` | `TEXT NOT NULL` | JSON 对象，保存校验后的工程、序列和片段 ID，以及轨道、时间、画面变换等参数。 |
| `status` | `TEXT NOT NULL` | `succeeded` 表示成功，`failed` 表示调用失败，`save_failed` 表示编辑完成但保存失败。 |
| `error_code` | `TEXT` | 失败的错误码。成功时为 `NULL`。 |
| `started_at` | `TEXT NOT NULL` | 操作开始时间，ISO 8601 格式，UTC。 |
| `finished_at` | `TEXT NOT NULL` | 操作结束时间，ISO 8601 格式，UTC。 |
