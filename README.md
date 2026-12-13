# SimpleVideoEdit

让AI用PR/AE等软件可控的做视频，而不是直接生成一坨

## 加入讨论

[![QQ 群 680759367](https://img.shields.io/badge/QQ-680759367-0077C8?style=for-the-badge&logo=qq&logoColor=white)](https://qm.qq.com/q/NsnbGVydY6)
[![Discord](https://img.shields.io/badge/Discord-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/SApxqVtKrk)

### Contributions are welcome

## 如何使用（Quick Start）

让Agent克隆本仓库并连接到本仓库的MCP

## 具体操作

SimpleVideoEdit 是面向 Adobe Premiere Pro（PR）与 After Effects（AE）的 Agent 辅助视频制作工具。Agent 通过 MCP 调用剪辑、合成、素材管理和效果工具，直接操作 Adobe 工程，保留可编辑的时间轴、图层与关键帧。

### 1. 安装运行环境

目前以下命令面向 Windows，请在项目根目录使用 PowerShell 执行。需要安装 Python 3.12、uv，以及所需的 Premiere Pro / After Effects。前端还需要 Bun 和 Node.js 20.19+ 或 22.12+（满足 Vite 8 的要求）。

```powershell
uv venv --python 3.12 --seed .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. 安装 Adobe 桥接插件

根据需要使用的 Adobe 软件安装对应插件：

```powershell
# Premiere Pro — Pymiere Link
.\service\pr\adapters\pymiere\install.ps1

# After Effects — SimpleVideoEdit AE Link
.\service\ae\adapters\jsxAep\install.ps1
```

脚本默认使用 CEP 11，使用 CEP 12 时在相应安装命令末尾添加 `-CepVersion 12`。安装后启动 Adobe 软件；若软件已经运行，请先保存工程再重启。PR 中确认「窗口 → 扩展 → Pymiere Link」已打开。AE Link 会随 AE 启动，若未自动加载，可尝试在「窗口 → 扩展」中打开 SimpleVideoEdit AE Link。

目前 PR 低于 25.6 的版本走 Pymiere 适配器，25.6 起的 UXP 适配器仍待实现，相关调用会返回 `501`。具体安装说明见下文。

### 3. 启动后端

```powershell
.\.venv\Scripts\python.exe -m core
```

开发时可添加 `--reload`。保持后端运行，默认地址为 `http://127.0.0.1:8000`。

- [健康检查](http://127.0.0.1:8000/api/health)
- [API 文档](http://127.0.0.1:8000/docs)

### 4. 为 Agent 接入 MCP

使用外部 Agent 进行视频制作时，需要选择支持 MCP stdio 的客户端，例如 Codex，并注册 SimpleVideoEdit MCP 服务。仅将 README 或制作需求交给 Agent，并不会建立 MCP 连接。

在项目根目录的 PowerShell 中执行：

```powershell
codex mcp add simple-video-edit --env "PYTHONPATH=$PWD" -- "$PWD\.venv\Scripts\python.exe" -m clients.mcp_server --base-url http://127.0.0.1:8000
```

如果希望 MCP 启动时自动尝试打开 Premiere Pro，可在命令末尾添加 `--start-premiere`。其他支持 stdio 的 MCP 客户端可以使用相同的 Python 启动命令与参数，并将工作目录或 `PYTHONPATH` 指向项目根目录。

注册完成后开启新的 Agent 会话，确认 `simple-video-edit` 的工具可用，并调用 `premiere_read_project` 或 `ae_read_project` 检查所需的工程连接状态。

### 5. 启动前端（可选）

在另一个终端，从项目根目录执行：

```powershell
cd fronted
bun install
bun run dev
```

打开 [localhost:5173](http://localhost:5173)，或终端显示的实际地址。前端与 MCP 共用同一个 FastAPI 后端，可查看工作间、工程数据和操作记录。仅通过 MCP 制作时，不必启动前端；需要交互功能时再启动。

## TODO

- [ ] **UXP 兼容层**：实现 Premiere Pro UXP 适配器，保留 Pymiere / CEP 旧版支持；完善 AE 的适配器抽象并在宿主支持相应能力时接入 UXP，统一工具接口与能力检测。
- [ ] **AI API 兼容**：在外部 MCP 接入之外，支持在创作工作台配置模型 API，兼容不同模型服务的工具调用、结构化输出及图片 / 视频理解能力，并复用现有工具调度层。
- [ ] **前端可视化规划与制作**：完善创作工作台，支持章节、文案、分镜、素材、时间轴与合成布局的可视化规划、编辑和预览，并将制作计划交给 Agent 执行。
- [ ] **效果兼容与管理**：完善 PR / AE 原生效果、第三方插件、转场、参数及关键帧的识别与编辑；处理不同软件版本、语言和插件安装环境的差异，明确不支持的能力。
- [ ] **PR / AE 协同制作**：完善合成与序列之间的素材交换、工程关联和变更同步，尽可能保留工程可编辑性。

## DEV

FastAPI 应用定义在 `core/api.py`，路由按职责放在 `core/routes/`，生命周期定义在 `core/lifecycle.py`。启动入口 `core/__main__.py` 将 `core.api:app` 交给 Uvicorn。Vue + Vite 前端位于 `fronted/`。

### 后端

后端使用 Python 3.12。在项目根目录用 uv 创建虚拟环境，再安装 Python 依赖。

```powershell
uv venv --python 3.12 --seed .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m core --reload
```

服务默认监听 `127.0.0.1:8000`，可用 `--host` 和 `--port` 指定地址。FastAPI 取得本机 Premiere 和 SQLite 的单实例锁后才初始化数据库和启动观察器。重复启动会提示已有后端在跑，关闭时会等观察器结束当前读取再释放锁。前端和 MCP 可以连接同一个后端。启动后可访问 [接口文档](http://127.0.0.1:8000/docs) 和 [健康检查](http://127.0.0.1:8000/api/health)。

SQLite 代码位于 `database/`。`connection.py` 管理数据库路径、连接、事务和初始化，`models.py` 定义表结构，`repositories/` 按工程、素材、版本、日志和工作间封装读写函数。数据库文件位于项目根目录的 `file_permissions.local.sqlite3`。

### 工具目录

`tools/runtime/dispatch.py` 负责工具调度和工程版本同步。`tools/` 中的 `execute` 直接引用对应业务函数。CRUD 在调用 Premiere 时通过 `service/pr/adapters/index.py` 转发。后端按运行中的 Premiere 版本选择，也可以从已有 `.prproj` 读取最后保存时的版本。低于 25.6 进入 Pymiere，25.6 起进入预留的 UXP 分支并返回 `501`。[Adobe UXP 版本说明](https://developer.adobe.com/uxp/guides/how-to/recipes/_shared/prerequisites)

工具按宿主放在 `tools/pr/` 和 `tools/ae/`，共用调度在 `tools/runtime/`。Premiere 工程参数在 `model/pr_project.py`，AE 工程参数在 `model/ae_project.py`。时间轴服务通过后端入口调用 Pymiere 的 `execute_element()`，拼装脚本后交给 `evaluate()` 发往 Premiere。批量执行位于 `tools/runtime/batch.py`。Pymiere 脚本放在 `service/pr/adapters/pymiere/jsx/`，由同级的 `premiere.py` 加载。

`service/pr/` 包含 Premiere 的工程、序列、片段、效果和适配器，素材放置在 `service/pr/element/`。创作脚本和素材登记、下载、分析分别放在共享的 `service/script/` 和 `service/element/`。业务入口可从对应包导入，例如 `from service.pr.element import place_image` 或 `from service.element import register_element`。

AE 适配器在 `service/ae/adapters/`。`jsxAep/` 提供 `ping()`、`run_script()` 和 `evaluate()`，`uxp/` 预留给 UXP。业务 JSX 位于 `jsxAep/jsx/`，面板源码在 `jsxAep/cep/`。Windows 下在项目根目录执行安装脚本。

```powershell
.\service\ae\adapters\jsxAep\install.ps1
```

脚本把面板装到 `%APPDATA%\Adobe\CEP\extensions\com.simplevideoedit.aelink`，并为当前用户启用对应版本的 CEP 开发模式，以便加载未签名的本地面板。默认使用 AE 2024 的 CEP 11，使用 CEP 12 的 AE（如 AE 2025）时加 `-CepVersion 12`。AE Link 会随 After Effects 启动。如果 AE 已在运行，安装后保存工程并重启。若面板未自动加载，可在「窗口 → 扩展」中打开 **SimpleVideoEdit AE Link**。面板在 `127.0.0.1:2000` 使用与 pydobe 相同的 `to_eval` 请求，已运行的 pydobe 面板也可以作为接收端。 [Adobe CEP 开发文档](https://github.com/Adobe-CEP/CEP-Resources/blob/master/CEP_11.x/Documentation/CEP%2011.1%20HTML%20Extension%20Cookbook.md) · [pydobe 的 Python 桥接](https://github.com/LisaGG89/pydobe/blob/main/pydobe/core.py)

```python
from service.ae.adapters.jsxAep import evaluate

info = evaluate("return {version: String(app.version), label: args.label};", {"label": "AE 连通性检查"})
```

AE 工程入口在 `service/ae/project/`，参数模型在 `model/ae_project.py`。FastAPI 和 MCP 提供 `ae_create_project`、`ae_read_project`、`ae_list_projects`、`ae_update_project` 和 `ae_delete_project`。创建默认写入 `projects/工程名/工程名.aep`。读取时省略 `project_id` 会同步 AE 当前工程，传入 `project_id` 则直接查 SQLite。各合成的 `layers` 按时间轴顺序列出图层 ID、时间范围、来源、静态变换和效果。`ae_list_projects` 查看已登记的工程。更新可保存、另存或修改色深。删除将已关闭的本地工程改名为同目录的 `.deleted` 文件，移除登记并返回恢复路径。

FastAPI 和 MCP 都提供四个 AE 生命周期工具。`ae_start_app` 启动 Windows 上的 After Effects 并返回 `bridge_ready`，自定义安装可传 `executable_path`。`ae_open_project` 接收 `.aep` 绝对路径或 AE 工程 ID。`ae_close_project` 保存并关闭当前工程，可用路径或 ID 核对目标。`ae_quit_app` 保存工程并正常退出应用。工程操作通过已打开的 AE Link 面板执行。首次未保存的工程会另存到 `projects/AE-Recovery-*.aep`，路径随结果返回。

AE 合成工具包括 `ae_create_composition`、`ae_switch_composition` 和 `ae_capture_frame`。用 `ae_read_project` 查询合成 ID。创建合成后会打开它并保存工程。抓帧使用当前活动合成，时间相对于合成起点；给 `times_seconds` 传多个时间点会得到一张带时间标签的 PNG。抓帧由 AE 原生渲染队列执行，按已保存输出模块模板的实际格式优先选择 PNG，也支持 TIFF、Photoshop 和 JPEG。可在 AE 的「编辑 → 模板 → 输出模块」中保存自定义 PNG 序列模板。

| 包 | 操作 |
| --- | --- |
| `project` | 创建、读取、切换、保存工程，整理素材箱 |
| `sequence` | 生成预设并创建序列 |
| `element` | 在时间轴上放置图片、视频和音频 |
| `clip` | 查询、移动、裁剪、变速、编辑画面、复制和删除单个 Premiere 时间轴片段 |
| `effect` | 读取效果目录与参数，添加片段效果、转场和关键帧 |

`project` 和 `effect` 的数据访问入口集中在各自的 `repository.py`。SQLite 查询和事务由 `database/repositories/` 实现。序列随工程快照保存。元素记录素材的规范路径、所关联的工程，以及各工程中的素材箱。同一个文件可以被多工程、多个序列里的 Premiere 片段引用。片段表记录所属序列、轨道、时间、属性和编辑版本。工程、素材元素和片段共用工程的写入事务。[项目表结构](docs/project_catalog.md)

### Premiere Pro 工程与序列工具

Windows 下在项目根目录安装 Pymiere Link。

```powershell
.\service\pr\adapters\pymiere\install.ps1
```

脚本从 Pymiere 上游下载固定版本的扩展包，校验 SHA-256 后安装到当前用户的 Adobe CEP 扩展目录。已有的 Pymiere Link 会保留。脚本默认启用当前用户的 CEP 11 开发模式，适用于 PR 2024。使用 CEP 12 时传 `-CepVersion 12`。安装后打开 Premiere Pro，如果已经运行就先保存工程并重启，再从「窗口 → 扩展」确认 **Pymiere Link**。 [Pymiere 安装说明](https://github.com/qmasingarbe/pymiere#installation) · [Adobe CEP 开发文档](https://github.com/Adobe-CEP/CEP-Resources/blob/master/CEP_11.x/Documentation/CEP%2011.1%20HTML%20Extension%20Cookbook.md#debugging-unsigned-extensions)

启动 Premiere Pro 和后端后，`premiere_create_project` 接收 `project_name`，创建 `projects/工程名/工程名.prproj` 并返回工程路径和 ID。也可单独传入 `project_path` 指定 `projects/` 内的绝对路径。直接指向 `projects/` 下的文件时，会先建同名子目录。遇到已有工程目录时返回 `409`。

创建时传 `switch_workspace: true`，保存并登记成功后就会把新工程绑定到当前工作间。

`premiere_create_sequence` 在工作间所关联的工程中创建并打开序列，然后保存工程。直接发 HTTP 请求时传入上一步返回的编辑版本。

```powershell
$project = Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/api/tools/premiere_create_project/invoke `
  -ContentType 'application/json; charset=utf-8' `
  -Body (@{ project_name = '新视频'; switch_workspace = $true } | ConvertTo-Json)

$sequence = @{
  expected_version = $project.edit_version
  sequence_name = '竖屏主序列'
  width = 1080
  height = 1920
  frame_rate = 29.97
  video_tracks = 5
  audio_tracks = 2
  audio_sample_rate = 48000
  drop_frame = $true
} | ConvertTo-Json

Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/api/tools/premiere_create_sequence/invoke `
  -ContentType 'application/json; charset=utf-8' -Body $sequence
```

只传序列名时，默认使用 1920×1080、30 fps、三条视频轨和三条标准音频轨、48 kHz 立体声。`23.976`、`29.97` 和 `59.94` 使用对应的精确分数帧率，`drop_frame` 只适用于 `29.97` 和 `59.94`。序列工具使用 `Project.newSequence(name, presetPath)` 读取参数生成的临时 `.sqpreset`，并返回序列 ID 和校验过的实际设置。[Premiere Project API](https://ppro-scripting.docsforadobe.dev/general/project/#projectnewsequence) · [Adobe 序列设置](https://helpx.adobe.com/premiere/desktop/edit-projects/change-clip-sequence/sequence-settings-reference.html)

### Premiere Pro 素材与属性工具

通过 `GET /api/tools` 查看输入结构，通过 `POST /api/tools/{name}/invoke` 调用。工具使用当前工作间的工程及其活动序列。直接发 HTTP 编辑请求时通过 `expected_version` 核对版本。`project_id` 和 `sequence_id` 可用于核对编辑目标。

| 工具 | 用途 |
| --- | --- |
| `premiere_switch_sequence` | 用 `premiere_read_project` 返回的 `sequence_id` 打开目标时间轴，后续编辑使用该活动序列。 |
| `premiere_capture_frame` | 抓取活动序列画面。传 `time_seconds` 取单帧，传 `times_seconds` 把多个时间点按顺序拼成一张带标签的 PNG，省略时抓播放头。HTTP 返回 `image_base64`，MCP 返回一张图和时间信息。 |
| `premiere_place_image` | 放置图片文件，可用 `duration_seconds` 设置显示时长，默认 3 秒。 |
| `premiere_place_video` | 放置视频片段，有源音频时一起放置。 |
| `premiere_place_audio` | 在指定音频轨放置音频片段。 |
| `premiere_place_text` | 用 `premiere_close_project` 保存并关闭目标工程后写入可编辑的原生文字，Premiere Pro 可以保持运行。可直接传 `font_size`，也可用 `fit_box` 按画面比例估算字号，两项均省略时用 72。 |
| `premiere_place_subtitle` | 用 `premiere_close_project` 保存并关闭目标工程后写入原生字幕，每次创建一条字幕轨。 |
| `premiere_place_adjustment_layer` | 通过 Pymiere 放置原生调整图层，支持指定工程中已有的调整图层素材。 |
| `premiere_read_effect_parameters` | 读取已应用在片段上的效果参数、值类型和关键帧。可按效果名称或组件编号筛选。 |
| `premiere_add_keyframes` | 按组件和参数编号给片段效果及原生文字、形状等图形图层设置关键帧，以参数查询返回的 `supports_keyframes` 为准。 |
| `premiere_analyze_audio` | 分析音频速度、节拍和起音点，可通过素材 ID 或音频路径调用。 |
| `premiere_download_media` | 接收 `url` 和可选的 `kind`（`auto`、`image`、`video`），匹配下载器并返回成功状态及文件路径。 |
| `premiere_analyze_media` | 传 `media_path` 自动识别单个素材，或传 `media_paths` 拼接图片。图片可设 `image_max_dimension` 和 `image_quality`，视频可设 `start_frame`、`end_frame` 和 `video_resolution`。 |

下载提示登录或拒绝访问时，在本机前端「工作间 → 下载登录」选择该网站的 Netscape `cookies.txt`，提交后自动重试。也可传 `request_cookies: true` 主动请求补交，再用 `request_id` 查询下载结果。MCP 和操作记录只接收状态与结果，匹配目标站点的 Cookie 仅用于本次下载。

下载文件和视频预览放在 `cache/image/日期/UUID/` 或 `cache/video/日期/UUID/`。视频预览使用 FFmpeg 和 ffprobe，默认最长边 640，原视频路径也会返回。传 `start_frame` 和 `end_frame` 可以取指定的零基帧范围，结束帧不包含在内。音轨节拍和起音点以预览开头为零点。MCP 返回图片内容或视频文件链接，把视频返回的 `video_understanding.video_path` 交给有权读取该文件的视频理解工具。
| `premiere_add_clip_effect` | 给视频或音频片段添加效果，返回组件编号供参数查询和关键帧工具使用。 |
| `premiere_move_clip_to_track` | 把片段移到同类型的现有轨道，保留时间位置、素材入出点和效果。 |
| `premiere_add_transition` | 在同轨且首尾相接的两段之间添加转场。 |

三种素材都用 `placement_seconds` 指定序列中的放置位置，默认使用当前播放头。音频和视频可用 `start_seconds` 指定从原素材第几秒开始截取，用 `duration_seconds` 指定保留多久。省略时使用素材当前的入点和可用出点。比如 `placement_seconds: 10`、`start_seconds: 2`、`duration_seconds: 3` 会把素材第 2 到第 5 秒放在序列第 10 秒。指定的时间按序列帧对齐，响应的 `start_seconds` 是实际序列起点，`source_in_seconds` 和 `source_out_seconds` 是实际素材入出点。[播放头位置](https://ppro-scripting.docsforadobe.dev/sequence/sequence/#sequencegetplayerposition) · [片段入出点](https://ppro-scripting.docsforadobe.dev/item/trackitem/#trackiteminpoint)

轨道从 1 开始编号。图片和视频的 `position: {x: 0.5, y: 0.5}` 表示画面中心，缩放和不透明度用百分数，旋转用度数。Premiere 先写入片段，再核对素材入出点。原素材写入范围已有片段或转场时返回 `409`，以保护目标轨道上的已有内容。

先用 `premiere_read_effect_parameters` 传 `clip_id`。返回的组件及参数编号从 0 开始，参数附带 `value_type`、`supports_keyframes`、读到的值和关键帧。音频片段传 `track_type: "audio"`。效果目录里的名称可用于筛选片段上同名的效果实例。[Premiere ComponentParam API](https://ppro-scripting.docsforadobe.dev/sequence/componentparam/)

`premiere_add_keyframes` 一次设置一个参数的多个关键帧。`value` 可传数值、布尔值、字符串或一维数值数组，类型须与 Premiere 参数一致。`time_seconds` 从序列起点计时，对齐后须落在正向 1 倍速片段的可见范围内。同一参数已有同帧关键帧时会更新该帧，成功后保存并同步工程版本。原有 `property` 简写仍可用于内置的画面属性。[Premiere 写关键帧接口](https://ppro-scripting.docsforadobe.dev/sequence/componentparam/#componentparamsetvalueatkey)

例如根据查询结果设置某个效果的强度。直接发 HTTP 请求时使用查询返回的 `edit_version` 作为 `expected_version`。

```json
{
  "clip_id": "片段 ID",
  "component_index": 2,
  "parameter_index": 0,
  "keyframes": [
    {"time_seconds": 2, "value": 0},
    {"time_seconds": 3, "value": 100}
  ]
}
```

添加效果传 `clip_id` 和安装中的 `effect_name`。换轨传 `clip_id` 和 `target_track`，轨道号从 1 开始。音频工具请求加 `track_type: "audio"`。已存在的目标轨道须有足够空位。

转场传 `left_clip_id`、`right_clip_id`、`effect_name` 和 `duration_frames`。例如 `duration_frames: 12, cut_frame: 4` 表示剪切点前 4 帧、剪切点后 8 帧。`cut_frame` 可从 `0` 取到 `duration_frames`，省略时取中点。工具核对两侧素材余量和写入后的实际起止位置，成功后保存。转场会出现在序列快照和前端项目详情中。[Adobe 转场素材余量说明](https://helpx.adobe.com/premiere/desktop/add-video-effects/apply-video-transitions/clip-handles-settings.html)

### Premiere 时间轴片段工具

片段工具以 `clip_id` 为目标，默认视频轨，音频片段传 `track_type: "audio"`。查询和编辑都使用工作间的活动序列，可传 `sequence_id` 核对。HTTP 写操作携带工程 `expected_version`。

| 工具 | 参数与用途 |
| --- | --- |
| `premiere_read_clip` | 查询片段的轨道、序列起止、素材入出点、速度和静态画面属性。 |
| `premiere_move_clip` | 传 `start_seconds` 修改同轨道上的序列起点，保留原时长。 |
| `premiere_move_clip_to_track` | 传 `target_track` 换轨，保留原序列起点。 |
| `premiere_cut_clip` | 传 `cut_seconds`，按序列时间切开片段。`keep` 可取 `both`、`left` 或 `right`，默认 `both`。响应返回保留段的片段 ID。 |
| `premiere_set_clip_speed` | 传正数 `speed`，例如 `2` 为两倍速。音视频按速度调整时长，静态图片和固定速率图形按倍率调整当前显示时长。 |
| `premiere_edit_clip_properties` | 更新视频片段的 `position`、`scale_percent`、`rotation_degrees` 或 `opacity_percent`。已有关键帧的参数使用关键帧工具编辑。 |
| `premiere_copy_clip` | 传 `placement_seconds`，可选 `target_track`，返回副本 ID。音频和画面分别按实际片段复制。 |
| `premiere_delete_clip` | 删除指定的实际片段，保留下游片段的时间位置。 |

目标范围已有其它片段或无关转场时返回冲突。移动和变速时允许片段带有原有转场，回读发现转场移除、连接变化或时长变化时，会在结果的 `transition_changes` 和操作日志里提示。静态素材的原生速度沿用 Premiere 的读数，响应中 `requested_speed` 记录请求倍率。[Premiere TrackItem](https://ppro-scripting.docsforadobe.dev/item/trackitem/) · [Adobe 社区的 QE 接口说明](https://community.adobe.com/feature-requests-730/request-for-timeline-editing-api-support-clip-track-movement-flattening-1621168)

### Premiere 视频效果目录

后端启动时会尝试同步一次效果目录。前端「数据」页显示普通视频效果、视频过渡和最近成功的同步时间。

调用 `POST /api/tools/premiere_read_effects/invoke`，请求体传 `{}`。工具通过 Pymiere 的 QE 接口读取当前 Premiere 安装中的普通视频效果和视频过渡。读取成功后同步到 SQLite 的 `effects` 表，分别标记为 `video_effect` 和 `video_transition`。`GET /api/effects` 可查看上次同步的记录，不需要连接 Premiere。[Pymiere 效果枚举](https://github.com/qmasingarbe/pymiere/blob/master/example_and_documentation.md#add-video-effect-using-qe)

### 工作间与保存

前端「工作间」可创建工作间、选择关联工程并查看操作记录。`POST /api/workspaces` 接受 `{}` 或带 `project_id` 的对象。`PATCH /api/workspaces/{workspace_id}` 更新工程关联，发送 `{"project_id": null}` 可解除关联。创建或更新后，该工作间成为当前工作间，由 `GET /api/workspace` 返回。后端重启时从 SQLite 恢复，后端包可调用 `core.workspace.get_current_workspace()` 读取。[工作间表结构](docs/workspace.md)

`premiere_switch_project` 接受目标 `.prproj` 的绝对路径或已登记的 `project_id`。工具会在 Premiere 激活目标，确认并读取工程后更新工作间。首次切换或创建并切换时会自动建立工作间。读取和编辑工具默认使用该关联，工作间未选工程时返回 `409 workspace_project_required`。[Premiere app.openDocument()](https://ppro-scripting.docsforadobe.dev/application/application/#appopendocument)

`premiere_open_project` 支持用路径或 ID 打开工程，也可省略参数打开当前工作间工程。`premiere_close_project` 先保存再关闭工程，并保留工作间关联。

`premiere_start_app` 启动 Premiere 并返回 Pymiere Link 的就绪状态。`premiere_quit_app` 和 `premiere_restart_app` 会先自动保存所有打开的工程，尚无路径的工程会另存到 `projects/` 下独立的目录。保存成功后才退出。重启默认恢复退出前的活动工程，可用 `reopen_project: false` 跳过恢复。[Premiere app.quit()](https://ppro-scripting.docsforadobe.dev/application/application/#appquit)

创建序列、放置素材成功后，工具自动保存相应的 `.prproj`。响应中的 `saved` 表示保存是否成功，自动保存失败时会同时返回已完成的编辑结果和 `save_error`，可单独重试保存。

手动保存调用 `POST /api/tools/premiere_save_project/invoke`，直接发 HTTP 请求时传入 `expected_version`。[Premiere Project.save()](https://ppro-scripting.docsforadobe.dev/general/project/#projectsave)

### 工程编辑版本

`GET /api/project` 返回当前工作间的工程详情及 `project.edit_version`。直接发 HTTP 写入请求时，把计划所依据的版本作为 `expected_version`，也可附上该工程的 `project_id` 确认工作间仍关联这个工程。工程工具入库后返回新的 `edit_version`。新建工程从版本 1 开始，旧工程第一次同步时建立版本 0 的基线。

后端会从打开的 Premiere 24.x 工程读取实时快照。它监听 CEP 内的变化信号，也定期核对细粒度属性。版本冲突返回 `409 version_conflict`，其中 `current_version` 是新版本，`changes` 包含请求版本之后的每次变化及字段前后值。也可用 `GET /api/project/changes?after_version=旧版本` 查询当前工程，或通过 `/api/projects/{project_id}` 及其 `/changes` 子路径查看指定工程。

Python 调用方可用 `tools.client.ProjectToolSession`。直接 HTTP 写入使用外层 `expected_version` 参数，MCP 调用由 `clients/mcp_server.py` 管理版本。

### 批量调整

`premiere_batch_adjust` 依次调用 `calls` 里的原工具。每项提供 `name` 和 `arguments`。参数值可用 `{"$ref": "0.clip_id"}` 取得前序工具结果，步骤编号从 0 开始。批量工具不能嵌套调用自身。

```json
{
  "calls": [
    {"name": "premiere_place_image", "arguments": {"media_path": "D:/素材/logo.png", "placement_seconds": 2, "duration_seconds": 2}},
    {"name": "premiere_move_clip_to_track", "arguments": {"clip_id": {"$ref": "0.clip_id"}, "target_track": 2}}
  ]
}
```

直接通过 HTTP 编辑当前工程时，在批量请求外层传一次 `expected_version`。MCP 自动携带版本。同一组连续编辑统一检查工程和版本，各步骤依次执行 JSX 并回读各自的结果，组末保存并同步一次。批量响应的 `edit_version` 是同步后的版本。同一组编辑只推进一次版本，操作日志也只写一条，并包含各步骤的状态。显式切换工程或读取完整工程时，会先完成当前编辑组。

步骤失败时返回逐项 `results`、`failed_index` 和 `skipped_count`。已确认的改动会保留。遇到未确认的改动时，后端尝试同步工程的实时状态，并暂缓自动保存。

### MCP 接入

`clients/mcp_server.py` 通过 stdio 提供 Premiere 和 After Effects 工具。它读取工具注册表，将请求转发给已经启动的 FastAPI。版本同步、自动保存和操作日志都由 FastAPI 处理。

安装 `requirements.txt` 后，在项目根目录的 PowerShell 中把服务注册给本机 Codex。`--base-url` 请填实际的后端地址，默认端口为 `8000`。

```powershell
codex mcp add simple-video-edit --env "PYTHONPATH=$PWD" -- "$PWD\.venv\Scripts\python.exe" -m clients.mcp_server --base-url http://127.0.0.1:8000
```

在服务命令末尾加 `--start-premiere`，MCP 子进程启动时会通过 FastAPI 在后台调用 `premiere_start_app`。握手和工具列表可立即返回，首个工具调用会等待这次启动尝试结束。FastAPI 须已运行，且 MCP 子进程能访问它。

开启新的 Codex 聊天后，可调用 `ae_read_project` 和 `premiere_read_project` 读取两边的工程。AE 通过 AE Link 执行合成及图层工具，PR 通过 Pymiere Link 执行序列及剪辑工具。其他支持 stdio 的宿主可使用同一启动命令和参数。[Codex MCP 配置](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)

协作制作时，将可拆分素材逐件导入 AE 或在 AE 中原生创建，保留独立图层，用 AE 关键帧、效果和预合成制作动画。PR 负责剪辑、音频与成片输出。工程交付保留 `.aep` 和 `.prproj`。MCP 制作说明禁止用 FFmpeg、外部脚本或第三方工具合成画面或预制动效再导入 Adobe 工程。

首次访问工程返回完整上下文。写操作遇到未知工程或版本冲突时，会暂停执行并返回工程快照或变更。工具调用后的变更随结果返回。显式调用 `premiere_read_project` 时可传 `full_context: true` 重新获取完整视图。MCP 连接在内存中记录已送达的工程版本，重连后从首次读取重新建立基线。

MCP 调用 `premiere_batch_adjust` 会提交后台任务并立即返回 `task_id`。用 `premiere_get_batch_status` 查询 `processed_steps`、`total_steps` 和 `current_tool`，任务结束后查询会返回各步骤结果以及工程变更。使用握手协议的客户端还会收到 `notifications/message` 完成通知。使用 2026-07-28 及后续协议的客户端通过任务查询取得完成状态。领取最终结果后，本连接会更新工程上下文并继续接收 Premiere 工具调用。FastAPI 在内存中保留最近 32 个任务，MCP 重连后可用任务 ID 查询。直接调用 `POST /api/tools/premiere_batch_adjust/invoke` 会同步返回批量结果。[MCP SDK 版本迁移](https://py.sdk.modelcontextprotocol.io/migration/#log-messages-are-delivered-only-to-requests-that-opt-in)

### 读取 Premiere 工程

`POST /api/tools/premiere_read_project/invoke` 传 `{}` 读取当前工作间的工程。可传 `project_id` 或 `project_path` 核对目标。工具返回活动序列 ID、各序列的轨道和片段、属性以及最新 `edit_version`。Python 客户端也可用 `invoke("premiere_read_project")` 获取实时上下文。

Python 通过 Pymiere Link 将 JSX 送进 Premiere 执行，读取的是 Premiere 内存中的工程，包括未保存改动。后台轮询和工具执行前的版本检查共用这套读取服务。读到新的 Premiere 改动时会同步 SQLite，重复读取同一状态会返回现有版本。

### Premiere 素材箱整理

`premiere_read_project` 的工程上下文包含 `bins` 和 `media_items`，可用于查看素材箱层级及素材当前位置。`premiere_organize_assets` 默认整理工作间工程中素材，按类型放到 `素材/图片`、`素材/视频` 等箱子。直接发 HTTP 请求时传入 `expected_version`。

`bins_by_type` 可覆盖类型对应的箱子，例如 `{"image":["素材","产品图"]}`。`placements` 可为单个文件指定箱子，例如 `[{"source_path":"D:/素材/logo.png","bin_path":["品牌","标识"]}]`。已有素材项会移动到指定箱子，尚未导入的文件会直接导入目标箱。设定 `organize_existing: false` 时只处理显式指定的素材。空的 `bin_path` 表示项目面板根目录。[素材箱表结构](docs/asset_catalog.md)

### 前端

在另一个终端从项目根目录运行以下命令。前端使用 Bun 管理依赖，Vite 8 需要 Node.js 20.19+ 或 22.12+。

```powershell
cd fronted
bun install
bun run dev
```

打开终端显示的前端地址（默认 [localhost:5173](http://localhost:5173)）。Vite 将 `/api` 请求转发到本地 FastAPI，页面会显示连接状态。

在 `fronted/` 运行 `bun run build` 可生成 `dist/`。部署构建产物时，将站点的 `/api` 请求转发到 FastAPI。
