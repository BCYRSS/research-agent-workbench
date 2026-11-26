# 科研智能体工作台模板（Research Agent Workbench）

> 一套面向理工科研究生的 **Antigravity + DeepSeek Harness (DSH) + Doc2X + Draw.io + Zotero/PPT** 科研协作框架与自动化工具箱（已去除全部个人隐私信息，欢迎 Fork 自用）。
>
> **免责与使用提示**：本项目仅供科研与工具链参考，具体场景与使用的工具请结合自身需求灵活调整；建议 Fork 后先备份现有配置，在本地（或自己的 ADE 智能体开发）环境中试跑通过后再正式投入使用。

---

## 一、这套东西能帮你解决什么问题？

很多同学刚开始用 AI 科研助手时，每次新开一个对话都要重新交代“我的专业方向、实验格式、不要编造文献、PPT 不要标红线、做完图自己先看一遍”。这套工作台把这些规矩、工具链路和模板沉淀成标准文件，让你做到：

1. **一次调教、跨会话与跨 Agent 复用**  
   通过标准 `AGENTS.md` + 模块化 `SKILL.md`，让 AI 记住你的学科背景、目录规范、纠错红线与写作习惯；换电脑、重装系统甚至换用别的 Agent（Claude Code、Cursor、OpenCode 等），拉下仓库就能快速复刻。
2. **双模型只读交叉审稿（Antigravity ↔ DeepSeek Harness）**  
   通过 [`tools/dsh-review/dsh_review.py`](./tools/dsh-review/dsh_review.py)，让主 AI 写完文献研读报告或初稿后，自动调用只读模式的 DeepSeek 进行“二审挑刺”，并按 **`[致命/必改]`、`[建议优化]`、`[存疑待核]`** 分级输出。
3. **复杂科研 PDF 自动走 Doc2X 预解析 + 缓存复用**  
   英文双栏论文里的化学式、数学公式与跨页三线表交给 `doc2x` CLI 自动转成带 LaTeX 的 Markdown，并按 SHA-256 与 `--reuse` 缓存复用，避免重复消耗页数额度。
4. **组会 PPT 去红线 + 科研流程图无头导出**  
   - [`templates/ppt_helper.py`](./templates/ppt_helper.py)：自动清除 PowerPoint 红色拼写波浪线（`noProof="1"`）、AI 列表圆点（`• `）及原生页码重影；
   - [`tools/drawio-helper/drawio_helper.py`](./tools/drawio-helper/drawio_helper.py)：驱动本地 Draw.io Desktop 无头导出高清 PNG（3 倍缩放）+ 裁边矢量 PDF + 内嵌源码 SVG，并强制视觉自检排版。
5. **Windows 免 TUN 代理启动器与自愈脚本**  
   [`tools/AntigravityProxy/`](./tools/AntigravityProxy/) 封装了进程级代理自愈、TUN 冲突自动隔离与上游版本校验逻辑（适配 `yuaotian/antigravity-proxy`）。

---

## 二、目录结构一览

```text
.
├── README.md                     # 本说明书
├── BOOTSTRAP.md                  # 新电脑装机清单（官方下载地址 + 依赖安装 + 还原对照表）
├── Sync-GitHubWorkbench.ps1      # 白名单同步与防泄密推库脚本（指向你自己的私有仓库）
├── rules/
│   ├── atv/
│   │   ├── AGENTS.md             # 主智能体（Antigravity）科研协作规范模板
│   │   └── session-log.md        # 科研产出工作台账模板
│   └── dsh/
│       └── AGENTS.md             # 辅助智能体（DeepSeek Harness）独立规范模板
├── configs/
│   └── dsh/                      # DSH desktop / headless 配置文件（deepseek-flash max，无密钥）
├── skills/                       # 原创科研工作流技能包（其余第三方技能请从原项目接入）
│   ├── lit-study-self/           # 文献精读-自读版（不做 PPT，重机理与课题启发）
│   ├── lit-report-ppt/           # 文献研读-组会汇报版（≤15 页 PPT + 大白话演讲稿）
│   ├── dsh-cross-review/         # Antigravity ↔ DSH 只读交叉审稿工作流
│   └── drawio-diagram/           # 本地 Draw.io 流程图/设备框图无头导出工作流
├── templates/
│   └── ppt_helper.py             # python-pptx 去红波浪线与通用排版辅助库
├── scripts/                      # 跨课题通用科研脚本占位区
├── notes/                        # 跨方向方法论与经验总结笔记占位区
└── tools/
    ├── dsh-review/               # dsh_review.py（流式超时 + doc2x 预解析 + 分级审稿）
    ├── drawio-helper/            # drawio_helper.py（本地 Draw.io Desktop 封装）
    └── AntigravityProxy/         # Windows 免 TUN 代理启动器与 TUN 兼容回归测试
```

---

## 三、Fork 后的 5 步快速上手指南

> ⚠️ **强烈建议**：Fork 本仓库后，如需存放你自己的课题细节或日常配置，请**在 GitHub 上新建或转为 Private（私有）仓库**再填入真实个人信息！

### 第 1 步：装好基础软件与运行库
对照 [`BOOTSTRAP.md`](./BOOTSTRAP.md) 装好 Git、Python（`pip install python-docx python-pptx pillow`）、Node.js（≥22），以及你需要的客户端（Antigravity、DeepSeek Harness、`@noedgeai-org/doc2x-cli`、Draw.io Desktop、Tavotto 等）。

### 第 2 步：克隆仓库并准备你的本地工作目录
```powershell
git clone https://github.com/<你的用户名>/<你的仓库名>.git D:\AGYTools\workbench
```
在本地建好两个独立工作区（建议路径，可按习惯修改）：
- 主科研工作区（如 `D:\ResearchWorkspace`），内建 `sessions\`、`shared\`、`shared\templates\`、`shared\scripts\`、`shared\notes\`、`_backup\`、`logs\`；
- DSH 独立工作区（如 `D:\DSH_Workspace`），与主工作区隔离，防止递归互相调用。

### 第 3 步：填写你自己的背景与路径（全局替换占位符）
拷贝 `rules/atv/AGENTS.md` 到你的主工作区根目录、`rules/dsh/AGENTS.md` 到 DSH 工作区根目录，并把文件中带尖括号 `<...>` 的占位符改成你自己的信息：
- `<你的学校/学院/专业>`、`<本科专业/技能优势>`
- `<导师姓名及研究方向>`、`<你的细分课题方向>`
- `<WORKSPACE_DIR>`（如 `D:\ResearchWorkspace`）、`<DSH_WORK_DIR>`（如 `D:\DSH_Workspace`）
- `<TOOLS_DIR>`（如 `D:\AGYTools`）、`<DRAWIO_EXE>`（你的 `draw.io.exe` 路径）

### 第 4 步：安装 Skills 与配置脚本
1. 把 `skills/` 目录下的 4 个工作流文件夹复制到 `%USERPROFILE%\.gemini\config\skills\`；
2. 把 `templates/ppt_helper.py` 复制到 `<WORKSPACE_DIR>\shared\templates\`，并放一张你自己的组会 `.pptx` 母版进去（修改 `ppt_helper.py` 顶部 `TEMPLATE_BASE` 或设置 `PPT_MASTER_TEMPLATE` 环境变量）；
3. 若使用 DSH 交叉审稿与 Draw.io 导出，可设置环境变量（或直接改脚本默认路径）：
   - `DEEPSEEK_API_KEY`：你的 DeepSeek API Key（**只存系统环境变量，绝不写进仓库文件**）
   - `DSH_CMD` / `DSH_WORK_DIR` / `DRAWIO_EXE`（若软件装在默认位置外，可用环境变量覆盖）
   - 把 `configs/dsh/` 下的补丁按需复制到 `%USERPROFILE%\.dsh\profiles\` 对应子目录。

### 第 5 步：测试与日常同步
- 测试 Draw.io 导出：`python tools/drawio-helper/drawio_helper.py check`
- 测试 DSH 交叉审稿：`python tools/dsh-review/dsh_review.py --help`
- 修改了自己的规则、Skills 或工具脚本后，先按你自己的环境调整 [`Sync-GitHubWorkbench.ps1`](./Sync-GitHubWorkbench.ps1) 顶部的本地路径变量，运行试跑确认：
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File .\Sync-GitHubWorkbench.ps1 -DryRun
  ```
  确认秘密扫描与变更列表无误，再去掉 `-DryRun` 即可安全推送到你自己的私有库。

---

## 四、使用与保密安全提醒

1. **云端保密红线**：DSH 交叉审稿与 `doc2x` 解析均调用云端 API，**未发表原始实验数据、专利交底书、导师未公开项目资料禁止直接上传**，送审前请先在本地脱敏。
2. **禁止提交凭据与大文件**：本仓库 `.gitignore` 与 `Sync-GitHubWorkbench.ps1` 默认拦截 `*.key`、`*.pem`、`*token*`、`*secret*`、`*.dll`、`*.exe` 与超过 `5 MB` 的文件；请勿把个人 `sessions/` 缓存、Zotero 数据库（`zotero.sqlite`）或科研大 PDF/PPT 塞进 Git 仓库。

---

## 五、上游开源项目致谢与生态说明（Credits）

本工作台工具链整合、调用或适配了以下优秀的开源项目与工具（**未在本仓库中打包分发原项目的二进制或完整源码，请从各自官方渠道获取安装，所有权利与许可均归原作者所有**）：

- **[yuaotian/antigravity-proxy](https://github.com/yuaotian/antigravity-proxy)**（`BSD-2-Clause`）：`tools/AntigravityProxy/` 的免 TUN `version.dll` 进程级代理方案源自该项目；本仓库仅包含外围自愈校准、TUN 冲突隔离与上游校验脚本，代理 DLL 本体需运行脚本自动从原仓库 Releases 拉取。
- **[jgraph/drawio-desktop](https://github.com/jgraph/drawio-desktop)**（`Apache-2.0`）：`tools/drawio-helper/` 调用本地官方 Draw.io Desktop 客户端的无头 `--export` / `--normalize` 能力实现矢量图表导出。
- **[Doc2X / `@noedgeai-org/doc2x-cli`](https://doc2x.noedgeai.com/help/zh-cn/api/doc2x-cli.html)**：`tools/dsh-review/` 集成其官方 CLI 完成科研 PDF/图片的 Markdown + LaTeX 预解析与 `--reuse` 缓存复用。
- **DeepSeek Harness (`dsh`)**：`tools/dsh-review/` 借助其官方无头只读模式完成跨模型交叉审稿；`configs/dsh/desktop/package.json` 中记录了原桌面端按需安装的实验市场与人格扩展包名（`@deepseek-ai/dsh-experimental-plugin-market-bundle`、`Xilin3/dsh-prompt-persona`）。
- **推荐搭配的第三方插件与生态项目（需按各自仓库说明自行安装）**：
  - **[zou172866/agy-cmd](https://github.com/zou172866/agy-cmd)**：Antigravity 桌面端自动路由与防卡壳/防停机调度插件
  - **[RMvdesi/obsidian-prism](https://github.com/RMvdesi/obsidian-prism)**（`GPL-3.0`）：Antigravity 光学主题、思考过程翻译与按需界面本地化套件
  - **[Tavotto/Tavotto](https://github.com/Tavotto/Tavotto)**（`GPL-3.0`）：论文统计图（matplotlib）桌面端交互微调与出版规范预检工具（接入后由软件自动写入 `tavotto-figure` Skill，本仓库未包含其技能文件）
  - **[msitarzewski/agency-agents](https://github.com/msitarzewski/agency-agents)** & **[catyyy/everything-antigravity](https://github.com/catyyy/everything-antigravity)**：角色提示词与扩展参考仓库
  - **[Koimsurai/Arke](https://github.com/Koimsurai/Arke)**、[Clash Verge Rev](https://github.com/clash-verge-rev/clash-verge-rev)、[Zotero](https://www.zotero.org/)、[Obsidian](https://obsidian.md/)
