# 项目表 `projects`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id` | `TEXT PRIMARY KEY NOT NULL` | Premiere 工程 ID。 |
| `name` | `TEXT NOT NULL` | 工程文件名，省略扩展名。 |
| `path` | `TEXT NOT NULL` | 工程绝对路径。 |
| `created_at` | `TEXT` | 文件创建时间，无法读取时为 `NULL`。 |
| `edited_at` | `TEXT` | 最近一次成功的工具编辑时间。首次登记已有工程时可取文件修改时间。 |
| `saved_at` | `TEXT` | 最近一次确认保存的时间。首次登记已有工程时可取文件修改时间。 |
| `edit_version` | `INTEGER NOT NULL` | 当前工程编辑版本。 |
| `snapshot_json` | `TEXT` | 后端内部使用的最近一次 Premiere 快照，用于识别手动改动。 |

# 素材元素表 `project_elements`

主键为 `element_id`。同一规范化文件路径对应一行素材元素。

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `element_id` | `TEXT PRIMARY KEY NOT NULL` | 全局素材标识，供片段引用。 |
| `path` | `TEXT` | 素材文件的规范化绝对路径。Premiere 内部素材可为空。 |
| `path_key` | `TEXT UNIQUE` | 用于素材去重的路径键，遵循系统路径的大小写规则。 |
| `project_bins_json` | `TEXT NOT NULL` | JSON 对象。工程 ID 为键，对应素材箱 ID 列表。空列表表示素材在该工程里未分配素材箱。 |
| `kind` | `TEXT NOT NULL` | 素材类型，例如图片、视频、音频、字幕或图形。 |
| `source_size_bytes` | `INTEGER` | 素材文件大小，单位为字节。 |
| `source_width`、`source_height` | `INTEGER` | 原素材宽高，单位为像素。 |
| `source` | `TEXT` | 素材的发现来源，例如素材页 URL、用户附件或本地素材库。未填写时为 `NULL`。 |
| `analyze` | `TEXT` | 通用素材分析描述，以 JSON 字符串存储，工程接口返回自然语言文本。未分析时为 `NULL`。 |
| `analysis_data_json` | `TEXT` | 可选的结构化分析结果，工程接口通过 `analysis_data` 返回。 |
| `registered_project_ids_json` | `TEXT NOT NULL` | 工具主动登记素材的工程 ID 数组，库内登记可跨 Premiere 快照同步保留。 |
| `created_at` | `TEXT NOT NULL` | 元素首次登记时间。 |

同一素材跨序列、跨工程放置时共用一个元素。导入项目面板就会登记素材，放置后关联真实片段。工程详情返回当前工程的元素，每个元素提供 `project_ids`、`bin_ids_by_project` 和在当前工程内使用该素材的 `clip_ids`。

`premiere_register_element` 可按本地文件绝对路径登记，或用已有 `element_id` 更新。每次主动登记都须提供 `source` 和 `analyze`。路径相同的素材共用一个元素 ID。

调用 `premiere_analyze_audio` 时可传 `element_id` 或 `media_path`。未登记的素材会加入当前工作间的工程素材目录。返回的 `analyze` 为描述文本，`analysis_data` 提供 `bpm`、`beat_times_seconds`、`onset_times_seconds`、`duration_seconds` 和 `sample_rate_hz`。节拍和起音时间点从原音频文件起点计时。默认直接返回已存记录，`force: true` 会重新计算并覆盖描述和数据。以前只做过节拍分析的素材也可用 `force: true` 补算起音。

# 序列表 `project_sequences`

主键为 `(project_id, sequence_id)`。序列从 Premiere 读取后写入，同一工程中的空序列也会登记。

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id` | `TEXT NOT NULL` | 所属工程 ID，关联 `projects`。 |
| `sequence_id` | `TEXT NOT NULL` | Premiere 序列 ID。 |
| `name` | `TEXT` | 序列名称。 |
| `width`、`height` | `INTEGER` | 序列宽高，单位为像素。 |
| `timebase` | `TEXT` | 每帧的 ticks 数。 |
| `settings_json` | `TEXT NOT NULL` | 序列设置，含可读取的序列入出点、工作区、时间码显示、采样率和声道设置。字段缺失表示本次读取未取得该值。 |

# 片段表 `project_clips`

主键为 `(project_id, sequence_id, clip_id)`。`(project_id, sequence_id)` 外键关联序列，`element_id` 外键关联素材元素。一段带源音频的视频可以登记多个实际片段，各有轨道、时间及编辑版本。

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id` | `TEXT NOT NULL` | 所属工程 ID。 |
| `sequence_id` | `TEXT NOT NULL` | 所属序列 ID。 |
| `clip_id` | `TEXT NOT NULL` | Premiere 时间轴片段 ID。 |
| `element_id` | `TEXT NOT NULL` | 所用素材元素 ID。 |
| `name` | `TEXT NOT NULL` | Premiere 中的片段名称。 |
| `track_type` | `TEXT NOT NULL` | 轨道类型，例如 `video` 或 `audio`。 |
| `track_number` | `INTEGER NOT NULL` | 轨道编号，从 1 开始。 |
| `start_seconds`、`end_seconds` | `REAL NOT NULL` | 片段在序列中的起止秒数。 |
| `start_ticks`、`end_ticks` | `TEXT NOT NULL` | 片段在序列中的准确起止 ticks。 |
| `source_in_seconds`、`source_out_seconds` | `REAL` | 素材中使用的入出点，单位为秒。静态图片为空。 |
| `source_in_ticks`、`source_out_ticks` | `TEXT` | 素材中使用的准确入出点 ticks。静态图片为空。 |
| `opacity_percent` | `REAL` | 静态不透明度，范围 0–100。使用关键帧或无法读取时为空。 |
| `properties_json` | `TEXT NOT NULL` | 片段的基本属性 JSON，包括静态变换、不透明度、速度和可读的模板文字。 |
| `effect_ids_json` | `TEXT NOT NULL` | 普通效果标识数组，按 Premiere 组件序号排列，包含内置组件。同名效果可以出现多次。 |
| `transition_effect_ids_json` | `TEXT NOT NULL` | 转场引用数组。格式为 `效果标识_Premiere 实例编号`，同一转场的关联片段使用相同引用。 |
| `edited_at` | `TEXT NOT NULL` | 该片段最近一次写入时间。 |
| `edit_version` | `INTEGER NOT NULL` | 该片段最近一次写入所对应的工程版本。 |

普通效果优先使用 Premiere 的内部名称，缺失时使用显示名称。转场的实例编号优先使用 Premiere 转场 ID，缺失时用快照键。序列快照的 `transitions` 中保留转场的基本时间范围和 `effect_ref`。普通效果参数和关键帧通过 `premiere_read_effect_parameters` 实时读取。

`GET /api/project` 和 `GET /api/projects/{project_id}` 分别返回 `elements` 和 `clips`。放置工具执行后，后端根据真实 Premiere 快照，在同一事务中登记素材、片段和工程版本。

# 版本记录表 `project_revisions`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id` | `TEXT NOT NULL` | 所属工程，外键关联 `projects.project_id`。 |
| `edit_version` | `INTEGER NOT NULL` | 本次写入后的版本，与工程 ID 组成主键。 |
| `base_version` | `INTEGER NOT NULL` | 本次写入前的工程版本。 |
| `source` | `TEXT NOT NULL` | `agent` 表示工具写入，`premiere` 表示检测到的 Premiere 内变更。 |
| `action` | `TEXT NOT NULL` | 工具名或 Premiere 内变更动作。 |
| `created_at` | `TEXT NOT NULL` | 本次版本时间。 |
| `changes_json` | `TEXT NOT NULL` | JSON 数组，每项包含字段路径 `path`、旧值 `before` 和新值 `after`。 |

日期时间使用 UTC ISO 8601。未知的素材尺寸或属性保留为空。
