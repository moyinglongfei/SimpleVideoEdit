# Premiere 工程表 `pr_project`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id` | `TEXT PRIMARY KEY NOT NULL` | Premiere 工程 ID。 |
| `name` | `TEXT NOT NULL` | 工程文件名，省略扩展名。 |
| `path` | `TEXT NOT NULL` | 工程绝对路径。 |
| `created_at` | `TEXT` | 文件创建时间，无法读取时为 `NULL`。 |
| `edited_at` | `TEXT` | 最近一次成功的工具编辑时间。首次登记已有工程时可取文件修改时间。 |
| `saved_at` | `TEXT` | 最近一次确认保存的时间。首次登记已有工程时可取文件修改时间。 |
| `script_id` | `TEXT` | 当前脚本 ID，外键关联 `scripts.script_id`。未设置时为 `NULL`。 |
| `edit_version` | `INTEGER NOT NULL DEFAULT 0` | 当前工程编辑版本。 |
| `snapshot_json` | `TEXT` | 后端内部使用的最近一次 Premiere 快照，用于识别手动改动。 |

# After Effects 工程表 `ae_project`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id` | `TEXT PRIMARY KEY NOT NULL` | 后端为 AE 工程分配的 ID。 |
| `name`、`path` | `TEXT NOT NULL` | 工程名称和规范化的 .aep 绝对路径。 |
| `path_key` | `TEXT NOT NULL UNIQUE` | 用于按路径识别原工程的键。另存到新路径时分配新的 ID。 |
| `created_at`、`edited_at` | `TEXT NOT NULL` | 工程创建时间与最近一次检测到工程变化的时间。 |
| `saved_at` | `TEXT` | 工程文件最后修改时间。 |
| `script_id` | `TEXT` | 当前脚本 ID，外键关联 `scripts.script_id`。未设置时为 `NULL`。 |
| `edit_version` | `INTEGER NOT NULL DEFAULT 0` | 后端维护的 AE 工程编辑版本。 |
| `snapshot_json` | `TEXT NOT NULL` | AE 工程状态、合成及其有序图层明细、项目面板文件夹及素材路径与位置。 |

AE 项目面板的文件夹结构见[工程文件夹表](asset_catalog.md#ae-工程文件夹表-folder)，文件素材位置记录在[素材元素表](#素材元素表-element)的 `ae_projects` 字段中。

# 脚本表 `scripts`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `script_id` | `TEXT PRIMARY KEY NOT NULL` | 脚本 ID。 |
| `project_id` | `TEXT NOT NULL` | 所属工程 ID，由 `project_type` 决定在哪张工程表查找。 |
| `project_type` | `TEXT NOT NULL` | `pr` 对应 `pr_project`，`ae` 对应 `ae_project`。 |
| `name` | `TEXT NOT NULL` | 脚本名称。 |

SQLite 触发器校验 `(project_type, project_id)` 对应的工程存在，并在删除工程时清理所属脚本。每个工程可以登记多份脚本，新建后设为当前脚本。创建和编辑工具默认采用当前工作间对应的工程。

# 章节表 `chapters`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `chapter_id` | `TEXT PRIMARY KEY NOT NULL` | 章节 ID。 |
| `script_id` | `TEXT NOT NULL` | 所属脚本，外键关联 `scripts.script_id`，随脚本删除。 |
| `name` | `TEXT NOT NULL` | 章节名称。 |
| `position` | `INTEGER NOT NULL` | 章节在脚本中的顺序，从 1 开始，在同一脚本内唯一。 |

# 脚本条目表 `script_items`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `script_item_id` | `TEXT PRIMARY KEY NOT NULL` | 脚本条目 ID。 |
| `chapter_id` | `TEXT NOT NULL` | 所属章节，外键关联 `chapters.chapter_id`，随章节删除。 |
| `position` | `INTEGER NOT NULL` | 条目在章节中的顺序，从 1 开始，在同一章内唯一。 |
| `text` | `TEXT NOT NULL` | 台词、画面文字或制作说明。 |
| `type` | `TEXT NOT NULL` | 自定义条目类型，例如快速字幕、间隔、展示图片。 |
| `start_seconds`、`end_seconds` | `REAL NOT NULL` | 条目在整份脚本中的起止秒数。 |
| `start_ticks`、`end_ticks` | `TEXT NOT NULL` | 内部计时用的十进制 ticks，与 PR 片段采用相同单位。 |
| `audio_element_ids_json`、`other_element_ids_json` | `TEXT NOT NULL` | 已保存的历史计划素材，读取时分别作为 `planned_audio_element_ids`、`planned_other_element_ids` 返回。新条目留空。 |
| `scene_layout_id` | `TEXT` | 该条目使用的画面布局 ID，关联 `scene_layout`。删除画面布局时清空此字段。 |
| `timeline_id` | `TEXT` | 可选的素材时间轴。由脚本所属工程类型解析为 PR 序列 ID 或 AE 合成 ID。API 中 AE ID 是整数。 |

时间从零开始跨章节累加。修改时长时，更新该条及所有后续条目的时间。API 返回 `placement_seconds`、`start_seconds`、`end_seconds` 和 `duration_seconds`。其中 `placement_seconds` 等于条目起点，可直接用于 PR、AE 放置工具。

读取时按目标时间轴上的实际片段或图层与条目时间重叠来计算 `audio_element_ids` 和 `other_element_ids`。一个素材可关联多个条目，同一条目里去重。时间区间包含起点、排除结束点。未指定 `timeline_id` 时，优先采用条目布局关联的同工程序列或合成，其次使用工程里唯一的时间轴。有多个候选时请指定时间轴。AE 只统计外部文件素材。放置、移动、裁切和删除后的引用随快照同步更新。

# 布局表 `layout`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `layout_id` | `TEXT PRIMARY KEY NOT NULL` | 布局 ID。 |
| `scene_layout_id` | `TEXT` | 所属画面布局，删除画面时级联删除区域。 |
| `layer_order` | `INTEGER` | 图层顺序，按提交列表从 1 开始编号，同一画面内唯一。MCP 脚本上下文按该字段索引区域。 |
| `name` | `TEXT NOT NULL` | 布局名称。 |
| `vertices_json` | `TEXT NOT NULL` | 按顺序排列的顶点坐标，格式为 `[[x, y], ...]`，坐标可为小数。 |
| `center_x`、`center_y` | `REAL NOT NULL DEFAULT 0` | 区域中心的画布像素坐标，随顶点写入或编辑时计算。采用多边形的有向面积质心，面积退化或结果超出外接矩形时取顶点坐标的算术平均值。 |
| `vertex_count` | `INTEGER`（存储生成列） | `GENERATED ALWAYS AS (json_array_length(vertices_json)) STORED`，随 `vertices_json` 自动同步。 |

`scene_layout_id` 与 `layer_order` 须同时为空或同时非空；未关联画面的保留区域两者均为 `NULL`。

# 画面布局表 `scene_layout`

一条记录代表一套画面布局。脚本条目用 `script_items.scene_layout_id` 选择布局，同一套布局可供多个条目使用。

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `scene_layout_id` | `TEXT PRIMARY KEY NOT NULL` | 画面布局 ID。 |
| `project_id` | `TEXT NOT NULL` | 画布所属工程 ID。 |
| `comp_id` | `INTEGER` | AE 画布。与 `project_id` 一起关联 `composition`。 |
| `sequence_id` | `TEXT` | PR 画布。与 `project_id` 一起关联 `sequence`。 |

`comp_id` 和 `sequence_id` 必须恰好填写一项。画面宽高从对应合成或序列读取。删除画布时会删除对应的画面布局和明细，并解除脚本条目的关联。

旧库迁移时，重复引用的区域会按引用分别保存，首条保留原 ID。未关联画面的旧区域保留，画面 ID 和图层顺序均为空。

读取脚本时，已关联的条目附带 `scene_layout`，包含画布尺寸和有序的布局区域。通过后端写入画面布局、图层顺序或区域顶点后，提交成功才触发脚本通知。工作间脚本中的布局变化会随 MCP 脚本资源和工具差异返回。

## 布局历史表 `layout_history`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `scene_layout_id` | `TEXT NOT NULL` | 所属画面布局。共享该布局的条目共用历史，删除布局时级联清除。 |
| `step` | `INTEGER NOT NULL` | 从 1 开始的保存顺序。 |
| `is_redo` | `INTEGER NOT NULL` | 0 表示可撤销，1 表示可重做。与画面布局 ID、保存顺序组成主键。 |
| `snapshot_json` | `TEXT NOT NULL` | 画布引用及所有区域的 ID、名称、顶点和图层顺序。恢复时重新计算中心点。 |

每次保存有效改动时记录上一个状态并清除重做记录。新布局的初始状态是所选画布上的空区域列表。撤销取可撤销记录中最大的一步，重做取可重做记录中最小的一步。恢复时用当前状态替换该步的快照并翻转 `is_redo`，整个操作在同一事务内完成。

布局接口返回 `can_undo`、`can_redo`。向条目的 `layout/undo` 或 `layout/redo` 发送 POST 请求，请求体为 `{"revision":"当前版本"}`。版本冲突返回 409，无可用历史或原画布已失效时返回 422。

# AE 工程版本表 `ae_project_revisions`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id`、`edit_version` | `TEXT NOT NULL`、`INTEGER NOT NULL` | 工程和版本号，构成主键。 |
| `base_version` | `INTEGER NOT NULL` | 变更前的后端工程版本。 |
| `source`、`action` | `TEXT NOT NULL` | 工具写入用 `agent` 和工具名，检测到的外部修改用 `after_effects` 和 `ae_change`。 |
| `created_at` | `TEXT NOT NULL` | 同步该版本的时间。 |
| `changes_json` | `TEXT NOT NULL` | 字段的 `path`、`before` 和 `after`，合成、图层和文件夹以稳定 ID 定位。 |

应用启动流程各自挂载 PR 和 AE 观察器。已手动打开应用时，也可调用对应的 `pr_start_app` 或 `ae_start_app` 挂载。AE 仅在自己的队列空闲时读取 `Project.revision` 和活动合成，工程、版本或工作间活动合成变化时获取快照；只有版本无法读取时才每 3 秒补查活动合成。工程目录保留全部合成的基础信息，但自动同步仅展开工作间活动合成的图层，其他合成沿用上次同步的图层缓存。显式读写和跨合成操作同步实际涉及的合成。`switch_composition` 关闭其他合成查看器并立即更新工作间活动合成。单纯切换或改变保存状态不会产生编辑版本，首次获取合成图层或发现其变化时会同步相应版本。编辑前读取操作目标并核对版本，冲突返回版本之后的变更。直接调用 API 时传 `expected_version`，MCP 在连接内记录已送达的工程版本。

版本增量可通过 `GET /api/ae/projects/{project_id}/changes?after_version=0` 查询。

# After Effects 合成表 `composition`

主键为 `(project_id, comp_id)`。工程快照同步时一起写入合成目录，删除工程记录时同时清理其合成。

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id` | `TEXT NOT NULL` | 所属工程，外键关联 `ae_project.project_id`。 |
| `comp_id` | `INTEGER NOT NULL` | AE 工程内的 `CompItem.id`。 |
| `name` | `TEXT NOT NULL` | 合成名称。 |
| `width`、`height` | `INTEGER NOT NULL` | 合成画面宽高，单位为像素。 |
| `pixel_aspect`、`frame_rate` | `REAL NOT NULL` | 像素宽高比和实际帧率。 |
| `duration_seconds`、`display_start_seconds` | `REAL NOT NULL` | 合成持续时间和显示时间码起点，单位为秒。 |
| `layer_count` | `INTEGER NOT NULL` | 合成中的图层数。 |
| `drop_frame` | `INTEGER NOT NULL` | 是否使用丢帧时间码，`1` 表示启用。 |
| `parent_comp_ids` | `TEXT` | 直接引用本合成的父合成 ID，按 ID 排序的 JSON 数组。独立根合成存 `NULL`，接口返回数组或 `null`。 |

工程快照中的 `active_comp_id` 指向最近一次读取或切换时的活动合成。

`ae_read_project` 在合成的 `layers` 中返回同步到 `layer` 的图层。

# After Effects 图层表 `layer`

主键为 `(project_id, comp_id, layer_id)`。读取实时工程和保存图层操作会同步这张表。删除合成时同时删除它的图层记录。

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id`、`comp_id` | `TEXT NOT NULL`、`INTEGER NOT NULL` | 所属工程和合成，共同关联 `composition`。 |
| `layer_id` | `INTEGER NOT NULL` | AE 的稳定 `Layer.id`，需要 AE 22.0 或更新。 |
| `layer_index` | `INTEGER NOT NULL` | 合成图层顺序，顶部为 1，接口中名为 `index`。 |
| `element_id` | `TEXT` | 外部文件素材的 `element.element_id`，按文件路径共用。预合成、纯色、形状、文字等原生图层的值为空。 |
| `parent_layer_id` | `INTEGER` | 同一合成内的父图层 ID。 |
| `name`、`kind` | `TEXT NOT NULL` | AE 图层名称和类型。 |
| `in_point_seconds`、`out_point_seconds` | `REAL NOT NULL` | 图层在合成时间上的生效区间，以秒表示。 |
| `start_time_seconds` | `REAL NOT NULL` | 图层源时间起点在合成中的位置，可以早于图层入点。 |
| `stretch_percent` | `REAL NOT NULL` | AE 时间伸缩比例，`100` 为正常播放。 |
| `opacity_percent` | `REAL` | 静态图层不透明度。 |
| `source_json` | `TEXT` | 来源文件项目项或嵌套合成的信息，可为空。 |
| `properties_json` | `TEXT NOT NULL` | 开关、画面尺寸、变换、关键帧或表达式状态、原生文字内容及样式等。 |
| `effects_json` | `TEXT NOT NULL` | 效果名称、匹配名、顺序和启用状态。 |
| `edited_at`、`edit_version` | `TEXT NOT NULL`、`INTEGER` | 该行最近一次有变化的同步时间及对应的后端 AE 工程编辑版本。 |

`place_element` 用 `comp_id` 指定合成，`placement_seconds`（兼容 `start_seconds`）决定放置时间，`duration_seconds` 可限制图层持续时间。视频和音频可用 `source_start_seconds` 从源素材中段开始。`read_layer` 可读取单层或整组图层，`cached: true` 时按 `project_id` 查本地记录。

PSD 可用 `element.kind=image` 和 `element.import_mode=layered` 导入。AE 保留每个图层的尺寸，并将导入得到的合成作为预合成放进目标合成。返回 `precomposition_id` 与预合成详情。内部图层各自登记，共用同一文件路径的 `element_id`。

`place_precomposition` 用 `source_comp_id` 指定已有合成，将它作为图层放到 `comp_id`。`precompose_layers` 用 `layer_ids` 指定原合成中的图层，并用 `comp_name` 命名新预合成。保存时同步内外合成、图层和 `parent_comp_ids`。

`copy_layer` 可传 `target_comp_id` 跨合成复制，省略时在原合成内复制。`move_layer` 必须传另一个 `target_comp_id`，确认新图层后才删除源图层。两个工具都可传 `target_index` 调整目标图层顺序。移动会返回因源图层移除而解除父子关系的 `detached_child_layer_ids`。

`update_layer` 用 `parent_layer_id` 设置同一合成内的父图层，显式传 `null` 解除父子关系。AE 会按原生父子绑定规则补偿变换，父子循环会被拒绝。

`update_layer` 用 `blending_mode` 设置混合模式。AE 23 或更新版本可传 `track_matte_layer_id` 和 `track_matte_type`，选择同一合成中的 Alpha、反向 Alpha、亮度或反向亮度遮罩。显式传 `track_matte_layer_id: null` 可解除。

`place_mask` 在现有图层上创建原生蒙版，并返回 `property_path`。`edit_path` 用 `path` 改静态路径，或用 `keyframes` 按合成秒数写蒙版和贝塞尔形状路径。顶点用属性局部坐标，切线相对各自顶点。图层快照中的 `masks` 和 `shape_paths` 记录路径状态，动画关键帧记录在 `animation` 中。

## AE 图层关系表 `layer_relationship`

主键为 `(project_id, comp_id, layer_id, relation_type)`，随所属图层或目标图层删除而级联删除。约束要求 `target_layer_id <> layer_id`，且仅当 `relation_type = 'track_matte'` 时 `matte_type` 非空。

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id`、`comp_id`、`layer_id` | `TEXT NOT NULL`、`INTEGER NOT NULL`、`INTEGER NOT NULL` | 拥有该关系的 AE 图层，外键关联 `layer`。 |
| `relation_type` | `TEXT NOT NULL` | `parent` 表示父图层，`track_matte` 表示轨道遮罩。每种关系在同一图层上最多一条。 |
| `target_layer_id` | `INTEGER NOT NULL` | 同一合成内的父图层或遮罩图层 ID，外键关联 `layer`。 |
| `matte_type` | `TEXT` | 轨道遮罩采样类型：`alpha`、`alpha_inverted`、`luma`、`luma_inverted`；父子关系时为 `NULL`。 |

# AE 效果目录表 `ae_effect`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `match_name` | `TEXT PRIMARY KEY NOT NULL` | AE 效果的语言无关内部名称。 |
| `display_name`、`category` | `TEXT NOT NULL` | 当前 AE 显示的效果名称和分类。 |
| `effect_version` | `TEXT` | 效果插件报告的版本。 |
| `ae_version`、`synced_at` | `TEXT NOT NULL` | 读取目录的 AE 版本和时间。 |

`ae_read_effects` 同步已安装效果，传 `cached: true` 时读取 SQLite。转场类效果沿用同一目录，通过 `add_effect` 施加在目标图层。动画预设是能包含多个效果、关键帧和表达式的 `.ffx` 文件，可用 `read_animation_presets` 查找，用 `apply_animation_preset` 应用到指定图层。

`ae_read_effect_parameters` 返回图层上各效果实例的 `effect_index`、参数的完整 `property_path` 和相对于该效果的 `parameter_path`。`update_effect` 用 `parameter_path` 写静态参数，也可切换效果开关。`delete_effect` 按实例顺序删除效果，可传 `match_name` 核对目标。

## AE 关键帧和缓动

1. 用 `read_keyframe_properties` 或 `ae_read_effect_parameters` 查询 AE 实际属性路径和关键帧。属性路径可混用匹配名和 1-based 编号，可定位变换、形状、蒙版、文字、效果参数和时间重映射。
2. 用 `ae_add_keyframes` 提交 `property_path` 和按合成秒数递增的 `keyframes`。默认保留其他关键帧，传 `replace_existing: true` 可以重建目标属性的关键帧。时间重映射使用 `['ADBE Time Remapping']`，按需传 `enable_time_remap: true`。
3. 缓动可用 `list_eases` 查询。内置 `linear`、`hold` 和 `ease`、`sine`、`power1–4`、`expo`、`circ` 的 `.in`、`.out`、`.inOut` 变体。命名缓动是 AE 原生 Bézier 近似。可在每一段传 `curve: {x1, y1, x2, y2}`，或在每帧直接传 `in_ease`、`out_ease` 的 `speed` 和 `influence`。

写入后回读 AE 实际关键帧。图层的 `animation` 明细记录时间、值、插值、缓动和空间切线，用于检测曲线编辑。表达式启用中的属性、AE 插件不公开的值，以及离散属性上不支持的插值，会给出对应错误。

# 素材元素表 `element`

主键为 `element_id`。同一规范化文件路径对应一行素材元素。

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `element_id` | `TEXT PRIMARY KEY NOT NULL` | PR 和 AE 共用的素材标识。PR 片段和 AE 图层的文件来源都可引用它。 |
| `path` | `TEXT` | 素材文件的规范化绝对路径。Premiere 内部素材可为空。 |
| `path_key` | `TEXT UNIQUE` | 用于素材去重的路径键，遵循系统路径的大小写规则。 |
| `pr_project_bins_json` | `TEXT NOT NULL` | JSON 对象。键是关联的 PR 工程 ID，值是该工程的素材箱 ID 数组。值为 `[]` 表示已关联工程、尚未分配素材箱。 |
| `ae_projects` | `TEXT NOT NULL DEFAULT '{}'` | JSON 对象。键是关联的 AE 工程 ID，值是该工程的文件夹 ID 数组。值为 `[]` 表示已关联工程，当前没有文件夹 ID。 |
| `kind` | `TEXT NOT NULL` | 素材类型，例如图片、视频、音频、字幕或图形。 |
| `source_size_bytes` | `INTEGER` | 素材文件大小，单位为字节。 |
| `source_width`、`source_height` | `INTEGER` | 原素材宽高，单位为像素。 |
| `source` | `TEXT` | 素材的发现来源，例如素材页 URL、用户附件或本地素材库。未填写时为 `NULL`。 |
| `analyze` | `TEXT` | 通用素材分析描述，以 JSON 字符串存储，工程接口返回自然语言文本。未分析时为 `NULL`。 |
| `analysis_data_json` | `TEXT` | 可选的结构化分析结果，工程接口通过 `analysis_data` 返回。 |
| `registered_project_ids_json` | `TEXT NOT NULL DEFAULT '[]'` | 需要保留登记的 PR 工程 ID 的 JSON 数组。即使 Premiere 快照中没有该素材，后端仍保留它与这些工程的关联。 |
| `created_at` | `TEXT NOT NULL` | 元素首次登记时间。 |

同一文件在多个 PR 或 AE 工程中共用一个素材 ID。接口根据 `pr_project_bins_json` 返回 `pr_project_ids`、`bin_ids_by_project` 和兼容字段 `project_ids`，同时返回 `ae_projects` 对象及其工程 ID 列表 `ae_project_ids`。PR 工程详情另外返回当前工程的 `clip_ids`。AE 只登记外部文件素材，引用这些文件的图层通过 `layers[].source.element_id` 关联素材。预合成图层通过 `source.comp_id` 指向合成。

`register_element` 可按本地文件绝对路径登记，或用已有 `element_id` 更新。每次主动登记都须提供 `source` 和 `analyze`，并把当前 PR 工程加入 `registered_project_ids_json`。`analyze_audio` 首次把素材关联到当前 PR 工程时也会记录该工程。

调用 `analyze_audio` 时可传 `element_id` 或 `media_path`。未登记的素材会加入当前工作间的工程素材目录。返回的 `analyze` 为描述文本，`analysis_data` 提供 `bpm`、`beat_times_seconds`、`onset_times_seconds`、`duration_seconds` 和 `sample_rate_hz`。节拍和起音时间点从原音频文件起点计时。默认直接返回已存记录，`force: true` 会重新计算并覆盖描述和数据。以前只做过节拍分析的素材也可用 `force: true` 补算起音。

# 序列表 `sequence`

主键为 `(project_id, sequence_id)`。序列从 Premiere 读取后写入，同一工程中的空序列也会登记。

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id` | `TEXT NOT NULL` | 所属工程 ID，关联 `pr_project`。 |
| `sequence_id` | `TEXT NOT NULL` | Premiere 序列 ID。 |
| `name` | `TEXT` | 序列名称。 |
| `width`、`height` | `INTEGER` | 序列宽高，单位为像素。 |
| `timebase` | `TEXT` | 每帧的 ticks 数。 |
| `settings_json` | `TEXT NOT NULL DEFAULT '{}'` | 序列设置，含可读取的序列入出点、工作区、时间码显示、采样率和声道设置。字段缺失表示本次读取未取得该值。 |

# 片段表 `clip`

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
| `effect_ids_json` | `TEXT NOT NULL DEFAULT '[]'` | 普通效果标识数组，按 Premiere 组件序号排列，包含内置组件。同名效果可以出现多次。 |
| `transition_effect_ids_json` | `TEXT NOT NULL DEFAULT '[]'` | 转场引用数组。格式为 `效果标识_Premiere 实例编号`，同一转场的关联片段使用相同引用。 |
| `edited_at` | `TEXT NOT NULL` | 该片段最近一次写入时间。 |
| `edit_version` | `INTEGER NOT NULL` | 该片段最近一次写入所对应的工程版本。 |

普通效果优先使用 Premiere 的内部名称，缺失时使用显示名称。转场的实例编号优先使用 Premiere 转场 ID，缺失时用快照键。序列快照的 `transitions` 中保留转场的基本时间范围和 `effect_ref`。普通效果参数和关键帧通过 `pr_read_effect_parameters` 实时读取。

`GET /api/project` 和 `GET /api/projects/{project_id}` 分别返回 `elements` 和 `clips`。放置工具执行后，后端根据真实 Premiere 快照，在同一事务中登记素材、片段和工程版本。

# PR 效果目录表 `pr_effect`

主键为 `(category, name)`。调用 `pr_read_effects` 同步当前 Premiere 安装中的效果时，在同一事务内全量替换本表并触发 `effects:pr` 资源更新通知。

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `category` | `TEXT NOT NULL` | 效果分类：`video_effect` 表示普通视频效果，`video_transition` 表示视频过渡。 |
| `name` | `TEXT NOT NULL` | Premiere 中的效果或转场名称。 |
| `premiere_version` | `TEXT NOT NULL` | 读取该目录时的 Premiere Pro 版本。 |
| `synced_at` | `TEXT NOT NULL` | 最近一次同步时间，UTC ISO 8601。 |

# 版本记录表 `pr_project_revisions`

| 字段 | SQLite 类型 | 含义 |
| --- | --- | --- |
| `project_id` | `TEXT NOT NULL` | 所属工程，外键关联 `pr_project.project_id`。 |
| `edit_version` | `INTEGER NOT NULL` | 本次写入后的版本，与工程 ID 组成主键。 |
| `base_version` | `INTEGER NOT NULL` | 本次写入前的工程版本。 |
| `source` | `TEXT NOT NULL` | `agent` 表示工具写入，`premiere` 表示检测到的 Premiere 内变更。 |
| `action` | `TEXT NOT NULL` | 工具名或 Premiere 内变更动作。 |
| `created_at` | `TEXT NOT NULL` | 本次版本时间。 |
| `changes_json` | `TEXT NOT NULL` | JSON 数组，每项包含字段路径 `path`、旧值 `before` 和新值 `after`。 |

日期时间使用 UTC ISO 8601。未知的素材尺寸或属性保留为空。
