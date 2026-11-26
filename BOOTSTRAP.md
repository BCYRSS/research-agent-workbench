# 新电脑 / 重装系统快速装机与恢复清单 (`BOOTSTRAP.md`)

> 本清单记录本工作台适配的基础运行库、科研客户端官方下载地址及还原对照表，供新机器一键恢复环境。

---

## 一、基础环境与必备运行库（先装这 5 样）

| 软件 | 建议安装位置 | 官方下载地址 / 安装命令 | 备注 |
| :--- | :--- | :--- | :--- |
| **Git for Windows** | 默认或 `D:\Program Files\Git` | https://git-scm.com/download/win 或 `winget install Git.Git` | 若走本地代理：`<br>` `git config --global http.https://github.com.proxy http://127.0.0.1:7897` |
| **GitHub CLI (`gh`)** | 默认路径 | https://cli.github.com/ 或 `winget install GitHub.cli` | 登录后执行 `gh auth login -h github.com -p https -w` 即可推拉自己的私有库 |
| **Node.js (≥ 22)** | 自定义非 C 盘目录 | https://nodejs.org/ | `doc2x-cli` 与 `obsidian-prism` 必需 |
| **Python (3.12+)** | 默认（勾选加入 PATH） | https://www.python.org/downloads/ | 装依赖：`pip install python-docx python-pptx pillow` |
| **Clash Verge Rev** | 自定义目录 | https://github.com/clash-verge-rev/clash-verge-rev/releases | 常用混合端口 `7897` |

---

## 二、核心 AI 客户端、文档与科研工具

| 软件 / 工具 | 建议位置 / 环境变量 | 官方下载地址 / 安装命令 | 说明 |
| :--- | :--- | :--- | :--- |
| **Google Antigravity** | `%LOCALAPPDATA%\Programs\antigravity\Antigravity.exe` | Google 官方客户端 | 主科研工作区建议建在独立目录（如 `D:\ResearchWorkspace`）；视觉插件需 `--remote-debugging-port=0` |
| **DeepSeek Harness (DSH)** | 默认或自选目录（可用 `DSH_CMD` 环境变量指定 `dsh.cmd`） | DeepSeek 官方 Harness 发布渠道 | 独立 DSH 工作区建议另建（如 `D:\DSH_Workspace`）；在系统配置环境变量 `DEEPSEEK_API_KEY` |
| **Doc2X CLI** | npm 全局包（`%APPDATA%\npm\doc2x.cmd`） | 文档：https://doc2x.noedgeai.com/help/zh-cn/api/doc2x-cli.html <br> 安装：`npm i -g @noedgeai-org/doc2x-cli@latest` | 装完运行 `doc2x login` 浏览器授权 |
| **Draw.io Desktop** | 自定义目录（可用 `DRAWIO_EXE` 环境变量指定 `draw.io.exe`） | https://github.com/jgraph/drawio-desktop/releases （选 `windows.zip` 便携版或安装版） | **注意辨别山寨网站**：只认 `jgraph/drawio-desktop` 官方仓库 |
| **Tavotto** | 自定义目录 + 客户端 MCP | https://github.com/Tavotto/Tavotto/releases | 论文统计图微调与期刊出版规范预检 |
| **Zotero 7** | 自定义目录 | https://www.zotero.org/download/ | **勿将 `zotero.sqlite` 放进普通网盘双向同步**，仅开 Zotero 官方元数据同步 + 定期冷备份 |
| **Obsidian** | 自定义目录 | https://obsidian.md/download | 可搭配 `shared/` 下的 `.md` 文献研读报告复习 |

---

## 三、Antigravity 常用增强插件仓库（可按需安装）

1. **智能路由与自动续跑（`agy-cmd`）**：`https://github.com/zou172866/agy-cmd`
2. **光学 UI / 前端汉化 / 思考翻译（`Obsidian Prism`）**：`https://github.com/RMvdesi/obsidian-prism`（Releases 提供免 Node 安装包，也可源码执行 `npm run install:plugin`）
3. **人设参考库（按需克隆）**：
   - `agency-agents`：`https://github.com/msitarzewski/agency-agents`
   - `everything-antigravity`：`https://github.com/catyyy/everything-antigravity`

---

## 四、从本仓库恢复配置与工具的对照表

Fork 并克隆本仓库后，按下面路径对应还原即可（`AntigravityProxy` 启动器首次运行会自动从 `yuaotian/antigravity-proxy` 拉取最新 `version.dll` 并校验 SHA-256）：

| 仓库内路径 | 还原到本机目标路径 | 说明 |
| :--- | :--- | :--- |
| `rules/atv/AGENTS.md` | `<WORKSPACE_DIR>\AGENTS.md` | 主科研工作区规范（先替换 `<...>` 占位符） |
| `rules/atv/session-log.md` | `<WORKSPACE_DIR>\logs\session-log.md` | 会话产出台账模板 |
| `rules/dsh/AGENTS.md` | `<DSH_WORK_DIR>\AGENTS.md` | DSH 独立工作区规范 |
| `configs/dsh/desktop/*` | `%USERPROFILE%\.dsh\profiles\desktop\` | DSH 桌面端配置补丁 |
| `configs/dsh/headless/*` | `%USERPROFILE%\.dsh\profiles\headless\` | DSH 无头审稿模型配置（`deepseek-flash` max） |
| `skills/*` | `%USERPROFILE%\.gemini\config\skills\` | 定制与精简版 Skills |
| `templates/ppt_helper.py` | `<WORKSPACE_DIR>\shared\templates\ppt_helper.py` | PPT 去红线工具（需自备 `.pptx` 母版） |
| `scripts/*` | `<WORKSPACE_DIR>\shared\scripts\` | 科研通用脚本 |
| `notes/*` | `<WORKSPACE_DIR>\shared\notes\` | 跨方向通用笔记 |
| `tools/dsh-review/*` | `<TOOLS_DIR>\dsh-review\` | DSH 无头交叉审稿脚本 |
| `tools/drawio-helper/*` | `<TOOLS_DIR>\drawio-helper\` | Draw.io 无头导出助手 |
| `tools/AntigravityProxy/*` | `<PROXY_DIR>\` | 独立免 TUN 代理启动器（上游：https://github.com/yuaotian/antigravity-proxy） |
