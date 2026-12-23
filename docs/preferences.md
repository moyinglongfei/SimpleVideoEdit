# 偏好表 `preferences`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `preference_id` | `TEXT PRIMARY KEY NOT NULL` | 偏好 ID。初始化时若表为空，自动创建默认记录 `default`。 |
| `allowed_fonts_json` | `TEXT` | 允许用于原生文字与字幕的字体 PostScript 名称 JSON 数组。`NULL` 表示允许所有本机已安装字体，空数组 `[]` 表示不允许任何字体。 |
| `prompt_preset_id` | `TEXT NOT NULL DEFAULT 'default'` | MCP 使用的提示词预设 ID，外键关联 `prompt_presets.prompt_preset_id`。 |
| `ae_export_formats_json` | `TEXT NOT NULL DEFAULT '{}'` | JSON 对象，按文件扩展名（小写不带点，如 `mp4`、`mov`）映射 AE 默认导出格式或输出模块模板名（如 `{"mp4": "AfterCodecs .mp4", "mov": "高品质"}`）。 |
| `is_current` | `INTEGER NOT NULL DEFAULT 0` | `1` 表示当前生效偏好，`0` 表示其他偏好。部分唯一索引 `preferences_single_current` 保证至多一条记录为 `1`。 |

新增或更新偏好时会校验引用的 `prompt_preset_id` 存在，并在同一事务中将目标偏好设为当前项。读取接口 `read_preference` 会结合本机已安装字体与 `allowed_fonts_json` 计算 `available_fonts`（PostScript 名称），同时返回 `ae_export_formats`。调用 `ae_export_composition` 未显式指定格式/模板时，会自动按输出文件扩展名查找 `ae_export_formats` 并匹配或从内置种子 `.aep` 自动注册对应输出模块模板。

# 提示词条目表 `prompt_entries`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `prompt_id` | `TEXT PRIMARY KEY NOT NULL` | 提示词条目 ID。自定义新建时由服务端生成 UUID。 |
| `name` | `TEXT NOT NULL` | 提示词名称，用于前端展示与按需索引标题。 |
| `type` | `TEXT NOT NULL DEFAULT 'system'` | 挂载类型，可自由填写。内置识别 `system`、`pr`、`ae`，其余自定义类型按需通过 `read_prompt` 读取。 |
| `content` | `TEXT NOT NULL` | 提示词正文。 |

不同 `type` 在 MCP 会话中的挂载时机：

* `system`：MCP 握手连接时直接拼接进 `InitializeResult.instructions`。
* `pr`：当前 MCP 会话首次读取 PR 工程（或首次编辑被要求先读工程）时附带在工具结果中，同会话不重复附带。
* `ae`：当前 MCP 会话首次读取 AE 工程（或首次编辑被要求先读工程）时附带在工具结果中，同会话不重复附带。
* 其他自定义类型（如 `motion`）：不在连接时展开正文，而是在开局 `instructions` 末尾列出条目标题与 `prompt_id`，供模型按需调用 `read_prompt` 读取。

# 提示词预设表 `prompt_presets`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `prompt_preset_id` | `TEXT PRIMARY KEY NOT NULL` | 预设 ID。内置默认预设为 `default`。 |
| `name` | `TEXT NOT NULL` | 预设名称。 |
| `prompt_ids_json` | `TEXT NOT NULL` | 按顺序引用 `prompt_entries.prompt_id` 的 JSON 数组，同一预设内不可重复引用同一条目。 |

保存预设前会校验引用的条目均存在于 `prompt_entries`。读取 `GET /api/preferences/current/instructions` 时，后端按预设中的顺序拆分条目并返回 `instructions`（`system` 正文加本预设其余条目标题）、`pr_instructions` 与 `ae_instructions`。

偏好、提示词条目和提示词预设写入提交后均触发 `preferences` 资源更新通知（见[工作间与资源通知](workspace.md#资源更新通知)）。MCP 中调用 `read_prompt` 传 `prompt_preset_id` 与 `activate: true` 可切换当前偏好使用的预设，同时刷新当前会话的 PR/AE 首次读提示词状态。
