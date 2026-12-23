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

脚本默认使用 CEP 11，使用 CEP 12 时在相应安装命令末尾添加 `-CepVersion 12`。安装后启动 Adobe 软件；若软件已经运行，请先保存工程再重启。PR 中确认「窗口 → 扩展 → Pymiere Link」已打开。AE Link 配置为后台加载，可用 `ae_start_app` 的 `bridge_ready` 确认连接。

目前 PR 低于 25.6 的版本走 Pymiere 适配器，25.6 起的 UXP 适配器仍待实现，相关调用会返回 `501`。具体安装说明见下文。

### 3. 启动后端（可选）

```powershell
.\.venv\Scripts\python.exe -m core
```

开发时可添加 `--reload`。默认地址为 `http://127.0.0.1:8000`。若仅通过 MCP 使用，可跳过此步：MCP 连接本地地址且后端未运行时会自动在后台拉起，并在 MCP 断开时自动退出（需要搭配前端页面或 `--reload` 时建议手动启动，MCP 会直接复用；加 `--no-auto-start-backend` 可关闭自动拉起）。

- [健康检查](http://127.0.0.1:8000/api/health)
- [API 文档](http://127.0.0.1:8000/docs)

### 4. 为 Agent 接入 MCP

使用外部 Agent 进行视频制作时，需要选择支持 MCP stdio 的客户端，例如 Codex，并注册 SimpleVideoEdit MCP 服务。仅将 README 或制作需求交给 Agent，并不会建立 MCP 连接。

在项目根目录的 PowerShell 中执行：

```powershell
codex mcp add simple-video-edit --env "PYTHONPATH=$PWD" -- "$PWD\.venv\Scripts\python.exe" -m client.MCP.main --base-url http://127.0.0.1:8000
```

在命令末尾加 `--start-premiere` 可自动启动 Premiere Pro，加 `--start-ae` 可自动启动 After Effects，两个参数可以一起用；只需单个宿主时可加 `--host pr` 或 `--host ae`（默认 `all`）减少暴露的工具与 Schema 体积。其他支持 stdio 的 MCP 客户端可以使用相同的 Python 启动命令与参数，并将工作目录或 `PYTHONPATH` 指向项目根目录。

注册完成后开启新的 Agent 会话，确认 `simple-video-edit` 的工具可用，并调用 `pr_read_project` 或 `ae_read_project` 检查所需的工程连接状态。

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

## 鸣谢

感谢以下项目的作者、贡献者和分享实现经验的社区成员。你们的工作为 SimpleVideoEdit 的 Adobe 自动化提供了工具和参考。

### Premiere Pro

- **Pymiere** 提供了 Python 接口和 Pymiere Link。我们用它把 ExtendScript 发送到运行中的 Premiere Pro，读取工程并编辑时间轴。 [项目仓库](https://github.com/qmasingarbe/pymiere)
- **py-premiere** 提供了 `.prproj` 文件读写能力。我们用它在已关闭的工程中创建原生文字图形和字幕。 [项目仓库](https://github.com/Pouf/py-premiere)

### After Effects

- **pydobe** 的 Python 与 CEP 桥接是我们实现 AE Link 的参考。我们的 JSX 请求接口沿用了它的 `to_eval` 格式。 [项目仓库](https://github.com/LisaGG89/pydobe)
- **after-effects-python** 展示了如何通过 AEGP 插件和 SDK 绑定在 AE 内运行 Python，为我们研究 AE 原生自动化提供了参考。 [项目仓库](https://github.com/LeoChabrier/after-effects-python)
- 感谢 Adobe Community 的 **MartinMH** 分享通过 `.ffx` 动画预设导入人偶图钉、再调整顶点偏移的方法。这为我们的图钉工具提供了起点。 [Create Puppet Pin programmatically](https://community.adobe.com/questions-529/create-puppet-pin-programmatically-29303)
