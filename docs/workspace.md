# 工作间表 `workspaces`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `workspace_id` | `TEXT PRIMARY KEY NOT NULL` | 服务端生成的工作间 UUID。 |
| `pr_project_id` | `TEXT` | 外键关联 `pr_project.project_id`。未选 PR 工程时为 `NULL`。 |
| `ae_project_id` | `TEXT` | 外键关联 `ae_project.project_id`。未选 AE 工程时为 `NULL`。 |
| `pr_sequence_id` | `TEXT` | 绑定工程在 PR 中实际打开的活动序列 ID。 |
| `ae_comp_id` | `INTEGER` | 绑定工程在 AE 中实际打开的活动合成 ID。 |
| `created_at` | `TEXT NOT NULL` | 创建时间，UTC ISO 8601，精确到毫秒。 |
| `updated_at` | `TEXT NOT NULL` | 最近一次创建或更新工作间的时间，格式同上。 |
| `is_current` | `INTEGER NOT NULL DEFAULT 0` | `1` 表示当前工作间，`0` 表示其他工作间。部分唯一索引保证至多一条记录为 `1`。 |

两条工程关联可独立修改，删除工程记录时自动清空对应关联。创建或更新工作间时，数据库在同一事务里切换当前项。当前工作间直接从 SQLite 读取。

活动序列和合成由宿主观察器同步，手动切换和工具切换都走同一条路径。只有绑定工程与宿主打开的工程匹配时才会写入目标。宿主关闭、桥接不可用或没有匹配目标时，字段为 `NULL`。启动时先清空上次的目标，等待观察器采样。新建布局优先选择匹配的目标，已保存的布局保留原画布。

## 资源更新通知

前端每个应用实例共用一条 `GET /api/events` 连接。MCP 客户端也通过该接口订阅脚本相关变化。SSE 的 `resources` 事件携带资源键数组，例如 `["workspace","project:pr:abc","layout:xyz"]`。数据库变更只在提交后通知，50 毫秒内的重复键合并。连接建立和重连时发送 `["*"]`，页面重新读取当前所需的数据。空闲时每 15 秒发送心跳，后端优雅关闭时立即结束所有 SSE 流。

| 资源键 | 读取范围 |
| --- | --- |
| `workspace` | 首页读取工作间列表，其他页面读取当前工作间。 |
| `preferences` | 偏好、提示词条目与提示词预设变更，详见[偏好与提示词表](preferences.md)。 |
| `host-timelines` | 首页读取 `GET /api/workspace/host-timelines`，显示 Adobe 实际打开的序列和合成。 |
| `project:{pr或ae}:{project_id}` | 对应宿主的工程列表、匹配的工程详情和版本增量。 |
| `scripts:{pr或ae}:{project_id}` | 该工程内的脚本和所选条目的布局。 |
| `layout:{scene_layout_id}` | 引用该画面的脚本和布局。未保存的草稿保留并提示冲突。 |
| `operations`、`operations:{project_id}` | 首页最近的操作记录和对应 PR 工程的操作记录。 |
| `effects:pr`、`effects:ae` | 当前打开的效果目录。 |
| `downloads`、`youtube` | 下载登录请求和 YouTube 登录状态。下载请求到期时额外读取一次。 |

PR 和 AE 的 JSX 观察器在同一次采样中读取活动目标和工程变更信号。实时接口分别返回 `pr` 和 `ae`，每项包含目标 ID、名称和工程路径，未检测到时为 `null`。该状态保存在内存中，可显示手动打开或尚未保存的工程里的活动目标。

`status.pr` 和 `status.ae` 分别返回 `running` 和 `bridge_ready`。Link 响应 JSX 探测后才显示已连接，尚未探测时 `bridge_ready` 为 `null`。

通用工具位于 `tools/common/`。`read_workspace` 返回当前工作间全部字段和宿主实时状态；`read_preference`、`read_prompt` 管理字体偏好与 MCP 提示词；`list_operations` 按时间倒序读取本项目的操作记录，支持用 `before_id` 分页。
