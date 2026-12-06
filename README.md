# 科研智能体工作台模板（Research Agent Workbench）

> 一套面向理工科研究生的 **Antigravity + DeepSeek Harness (DSH) + Doc2X + Draw.io + Zotero/Obsidian/PPT + 零 Token 顶刊雷达** 全链路科研协作框架与自动化工具箱（已完全脱敏，欢迎 Fork 自用）。
>
> 全链路五阶段实操架构详见 [`notes/WORKFLOW_GUIDE.md`](./notes/WORKFLOW_GUIDE.md)；新电脑完整装机步骤见 [`BOOTSTRAP.md`](./BOOTSTRAP.md)。
>
> **免责与使用提示**：本项目仅供科研与工具链参考，具体场景与使用的工具请结合自身需求灵活调整；建议 Fork 后先备份现有配置，在本地（或自己的 ADE 智能体开发）环境中试跑通过后再正式投入使用。

---

## 一、这套东西能帮你解决什么问题？

很多同学刚开始用 AI 科研助手时，每次新开一个对话都要重新交代“我的专业方向、实验格式、不要编造文献、PPT 不要标红线、做完图自己先看一遍”。这套工作台把这些规矩、工具链路和模板沉淀成标准文件，覆盖 **查文献 → 存库同步 → 精读与汇报 → 多模型交叉审稿 → 制图与每日追踪** 完整闭环：

1. **一次调教、跨会话与跨 Agent 复用**  
   通过标准 `AGENTS.md` + 模块化 `SKILL.md`，让 AI 记住你的学科背景、目录规范、纠错红线与写作习惯；换电脑、重装系统甚至换用别的 Agent（Claude Code、Cursor、OpenCode 等），拉下仓库就能快速复刻。
2. **真文献防编造检索 + 多库规范布尔检索式**  
   - 配合 MIT 开源的 **`paper-lookup`**（按需单目录安装，避免 Token 膨胀）直查 OpenAlex / Crossref / Europe PMC 等 18 个开放接口，核验真实 DOI 与英文高频词；
   - [`skills/lit-query-builder/`](./skills/lit-query-builder/SKILL.md) 输出符合 WoS / Scopus / ScienceDirect（`<= 8` 布尔符约束）/ CNKI 知网 / 万方语法的检索式及一键直达链接。
3. **Zotero + ZotMoov + Obsidian + Google Drive 零冲突同步**  
   Zotero 附件集中外挂纯 PDF 文件夹（配合 `baseAttachmentPath` 跨机相对路径）、Obsidian 5 类目录（`01_研读报告` ～ `05_工作流与系统手册`）自动归档纯净 `.md` 终稿（>3 节附原生 `[[#章节]]` 目录）、正则屏蔽网盘/插件同步冲突，无缝对接 Google Drive 与 NotebookLM。
4. **双模型与可选云端三方只读交叉审稿（Antigravity ↔ DSH / 云端 Qoder）**  
   - [`tools/dsh-review/dsh_review.py`](./tools/dsh-review/dsh_review.py)：主 AI 写完文献研读报告或初稿后，自动调用只读模式 DeepSeek（`high` 推理 + 1M 上下文 + `1200s` 超时 + 最多 4 轮受控联网核查）进行“二审挑刺”，按 **`[致命/必改]`、`[建议优化]`、`[存疑待核]`** 分级输出；
   - [`tools/qoder-review/qoder_bridge.py`](./tools/qoder-review/qoder_bridge.py)：可选通过 SSH 调度云端 Qoder CN CLI，在隔离目录对非涉密素材进行异构三方盲审（已放开只读 `WebSearch`/`WebFetch` 核查，支持多 `--target` 连带上传原文献/原数据）或云端纯 Python / 网页脚本开发（全参数支持环境变量覆盖）。
5. **复杂科研 PDF 自动走 Doc2X 预解析 + 缓存复用**  
   英文双栏论文里的化学式、数学公式与跨页三线表交给 `doc2x` CLI 自动转成带 LaTeX 的 Markdown，并按 SHA-256 与 `--reuse` 缓存复用，避免重复消耗页数额度。
6. **标准化精读 + 组会 PPT 去红线 + 科研流程图无头导出 + 交付去痕**：
   - [`templates/markdown/文献研读报告_标准模板.md`](./templates/markdown/%E6%96%87%E7%8C%AE%E7%A0%94%E8%AF%BB%E6%8A%A5%E5%91%8A_%E6%A0%87%E5%87%86%E6%A8%A1%E6%9D%BF.md)：统一精读结构（〇 基本信息 ～ 十一 参考文献 + 附：个人笔记），适配机理/工程设备/方法综述三类论文；
   - [`scripts/ppt_helper.py`](./scripts/ppt_helper.py) & [`scripts/build_toc_digest_ppt.py`](./scripts/build_toc_digest_ppt.py)：自动清除 PowerPoint 红色拼写波浪线（`noProof="1"`）、AI 列表圆点（`• `）及原生页码重影，并保存即触发元数据去痕；
   - [`scripts/clean_metadata.py`](./scripts/clean_metadata.py)：对交付的 `.docx` / `.pptx` / `.pdf`（含 XMP）/ `.png` / `.drawio` 一键清洗开源库、Agent、假日期与异常时长指纹（`--audit` 零命中复验）；
   - [`tools/drawio-helper/drawio_helper.py`](./tools/drawio-helper/drawio_helper.py)：驱动本地 Draw.io Desktop 无头导出高清 PNG（3 倍缩放）+ 裁边矢量 PDF + 内嵌源码 SVG，并强制视觉自检排版。
7. **24/7 零 LLM Token 顶刊雷达 + NotebookLM 双语自动喂料**  
   - [`scripts/cloud-journal-tracker/`](./scripts/cloud-journal-tracker/README.md)：在低配云端 ECS 以纯 Python（RSS + Crossref + OpenAlex/Europe PMC）定时抓取期刊目录与摘要，0 LLM Token 消耗，输出随机 Token 保护的静态网页与月度 `.md` 归档；
   - [`scripts/gas_notebooklm_sync.js`](./scripts/gas_notebooklm_sync.js)：Google Apps Script 调用免费内置 `LanguageApp` 自动翻译为中英双语并静默追加至 Google Docs 供 NotebookLM 读取（默认关闭 Gmail 邮件打扰）；[`scripts/Pull-CloudJournals.ps1`](./scripts/Pull-CloudJournals.ps1) 一键拉回本地。
8. **Windows 免 TUN 代理启动器与自愈脚本**  
   [`tools/AntigravityProxy/`](./tools/AntigravityProxy/) 封装了进程级代理自愈、TUN 冲突自动隔离与上游版本校验逻辑（适配 `yuaotian/antigravity-proxy`）。

---

## 二、目录结构一览

```text
.
├── README.md                              # 本说明书
├── BOOTSTRAP.md                           # 新电脑装机清单（官方下载地址 + 依赖安装 + 还原对照表）
├── Sync-GitHubWorkbench.ps1               # 白名单同步与防泄密推库脚本（指向你自己的私有仓库）
├── rules/
│   ├── atv/
│   │   ├── AGENTS.md                      # 主智能体（Antigravity）科研协作规范模板
│   │   └── session-log.md                 # 科研产出工作台账模板
│   └── dsh/
│       └── AGENTS.md                      # 辅助智能体（DeepSeek Harness）独立规范模板
├── configs/
│   └── dsh/                               # DSH desktop / headless 配置文件（deepseek-flash high + 1M，无密钥）
├── skills/                                # 原创科研工作流技能包（其余第三方技能请从原项目按需接入）
│   ├── lit-query-builder/                 # 多库（WoS/Scopus/ScienceDirect/知网/万方）规范检索式构建
│   ├── lit-study-self/                    # 文献精读-自读版（套用标准模板 + 同步纯净报告至 Obsidian）
│   ├── lit-report-ppt/                    # 文献研读-组会汇报版（≤15 页去红线 PPT + 大白话演讲稿）
│   ├── dsh-cross-review/                  # Antigravity ↔ DSH 只读交叉审稿工作流
│   ├── qoder-cross-review/                # 可选：SSH 调度云端 Qoder CLI 三方盲审与纯 Python/网页开发
│   └── drawio-diagram/                    # 本地 Draw.io 流程图/设备框图无头导出工作流
├── templates/
│   ├── README.md                          # 多格式模板库总索引与分区规范
│   ├── markdown/                          # 文献研读报告标准模板（〇～十一 + 附）与说明
│   ├── ppt/                               # PPT 制片规范卡（放入你自己的 .pptx 母版）
│   └── drawio/                            # Draw.io 官方工程/流程底稿引入指引
├── scripts/
│   ├── clean_metadata.py                  # Office/PDF/PNG/Draw.io 隐藏元数据审计与自动清洗
│   ├── ppt_helper.py                      # python-pptx 去红波浪线与自动去痕辅助库
│   ├── build_toc_digest_ppt.py            # 期刊目录分享 PPT 自动化生成脚本
│   ├── cloud-journal-tracker/             # 零 LLM Token 24/7 纯 Python 顶刊目录与学科动态追踪器
│   ├── stylekit-bridge/                   # 全站主题换肤桥接组件（151 套主题，零 CORS）
│   ├── gas_notebooklm_sync.js             # Google Apps Script 免费双语翻译 -> Google Docs（NotebookLM 源）
│   └── Pull-CloudJournals.ps1             # 一键通过 SSH/SCP 拉取云端月度论文归档至本地
├── notes/
│   └── WORKFLOW_GUIDE.md                  # 通用研究生科研 AI 工作流五阶段全链路指南
└── tools/
    ├── dsh-review/                        # dsh_review.py（流式超时 + doc2x 预解析 + 分级审稿）
    ├── drawio-helper/                     # drawio_helper.py（本地 Draw.io Desktop 封装）
    ├── qoder-review/                      # qoder_bridge.py（SSH 调度云端 Qoder CLI，环境变量解耦）
    └── AntigravityProxy/                  # Windows 免 TUN 代理启动器与 TUN 兼容回归测试
```

---

## 三、Fork 后的 5 步快速上手指南

> ⚠️ **强烈建议**：Fork 本仓库后，如需存放你自己的课题细节或日常配置，请**在 GitHub 上新建或转为 Private（私有）仓库**再填入真实个人信息！

### 第 1 步：装好基础软件与运行库
对照 [`BOOTSTRAP.md`](./BOOTSTRAP.md) 装好 Git、Python（`pip install python-docx python-pptx pillow requests`）、Node.js（≥22），以及你需要的客户端（Antigravity、DeepSeek Harness、`@noedgeai-org/doc2x-cli`、Draw.io Desktop、Tavotto、Zotero 7 + ZotMoov、Obsidian 等）。

### 第 2 步：克隆仓库并准备你的本地工作目录
```powershell
git clone https://github.com/<你的用户名>/<你的仓库名>.git D:\AGYTools\workbench
```
在本地建好独立工作区（建议路径，可按习惯修改）：
- 主科研工作区（如 `D:\ResearchWorkspace`），内建 `sessions\`、`shared\`、`shared\templates\`、`shared\scripts\`、`shared\notes\`、`_backup\`、`logs\`；
- DSH 独立工作区（如 `D:\DSH_Workspace`），与主工作区隔离，防止递归互相调用；
- 文献库根目录（如 `D:\ResearchLibrary`），内建 `Zotero_PDFs\` 与 Obsidian 库 `Notes\研读报告\`。

### 第 3 步：填写你自己的背景与路径（全局替换占位符）
拷贝 `rules/atv/AGENTS.md` 到你的主工作区根目录、`rules/dsh/AGENTS.md` 到 DSH 工作区根目录，并把文件中带尖括号 `<...>` 的占位符改成你自己的信息：
- `<你的学校/学院/专业>`、`<本科专业/技能优势>`
- `<导师姓名及研究方向>`、`<你的细分课题方向>`
- `<WORKSPACE_DIR>`（如 `D:\ResearchWorkspace`）、`<DSH_WORK_DIR>`（如 `D:\DSH_Workspace`）
- `<TOOLS_DIR>`（如 `D:\AGYTools`）、`<DRAWIO_EXE>`（你的 `draw.io.exe` 路径）、`<OBSIDIAN_VAULT>`（你的 Obsidian 研读目录）

### 第 4 步：安装 Skills、模板与环境变量
1. 把 `skills/` 下的自定义工作流文件夹复制到 `%USERPROFILE%\.gemini\config\skills\`；
2. 按 [`BOOTSTRAP.md`](./BOOTSTRAP.md) 中的 Git `sparse-checkout` 命令按需单独安装 `K-Dense-AI/scientific-agent-skills` 的 `skills/paper-lookup`（避免一次性塞入上百个无关技能消耗系统提示词 Token）；
3. 把 `scripts/*` 复制到 `<WORKSPACE_DIR>\shared\scripts\`，把 `templates/markdown/文献研读报告_标准模板.md` 复制到 `<WORKSPACE_DIR>\shared\templates\markdown\`，并在 `shared\templates\ppt\` 放入你自己的组会 `.pptx` 母版（通过 `PPT_MASTER_TEMPLATE` / `PPT_TOC_TEMPLATE` 环境变量或默认命名 `master_template.pptx` 指定）；
4. 按需设置系统环境变量（**密钥与个人配置只放环境变量或本地私有文件，绝不写进公共仓库**）：
   - `DEEPSEEK_API_KEY`：DeepSeek API Key（DSH 审稿）
   - `OPENALEX_API_KEY`：OpenAlex 免费 API Key（提高文献检索速率上限）
   - `DSH_CMD` / `DSH_WORK_DIR` / `DRAWIO_EXE`：覆盖工具默认路径
   - `QODER_SSH_HOST` / `TOOLS_DIR`：若启用云端 Qoder 协同，指定 SSH 别名与工具目录
   - 把 `configs/dsh/` 下的补丁按需复制到 `%USERPROFILE%\.dsh\profiles\` 对应子目录。

### 第 5 步：测试、可选云端追踪与日常同步
- 测试 Draw.io 导出：`python tools/drawio-helper/drawio_helper.py check`
- 测试 DSH 交叉审稿：`python tools/dsh-review/dsh_review.py --help`
- （可选）按 [`scripts/cloud-journal-tracker/README.md`](./scripts/cloud-journal-tracker/README.md) 部署 24/7 云端顶刊追踪雷达并接入 NotebookLM；
- 修改了自己的规则、Skills 或工具脚本后，先按你自己的环境调整 [`Sync-GitHubWorkbench.ps1`](./Sync-GitHubWorkbench.ps1) 顶部的本地路径变量，运行试跑确认：
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File .\Sync-GitHubWorkbench.ps1 -DryRun
  ```
  确认秘密扫描与变更列表无误，再去掉 `-DryRun` 即可安全推送到你自己的私有库。

---

## 四、使用与保密安全提醒

1. **云端保密红线**：DSH 交叉审稿、`doc2x` 解析与云端 Qoder CLI 均调用远端算力，**未发表原始实验数据、专利交底书、导师未公开项目资料禁止直接上传**，送审前请先在本地脱敏；云端无人值守追踪脚本严禁写入个人套餐 Key。
2. **禁止提交凭据与大文件**：本仓库 `.gitignore` 与 `Sync-GitHubWorkbench.ps1` 默认拦截 `*.key`、`*.pem`、`*token*`、`*secret*`、`*.dll`、`*.exe` 与超过 `5 MB` 的文件；请勿把个人 `sessions/` 缓存、Zotero 数据库（`zotero.sqlite`）或科研大 PDF/PPT 塞进 Git 仓库。

---

## 五、上游开源项目致谢与生态说明（Credits）

本工作台工具链整合、调用或适配了以下优秀的开源项目与开放基础设施（**未在本仓库中打包分发原项目的二进制或第三方完整源码，请从各自官方渠道获取安装，所有权利与许可均归原作者所有**）：

- **[yuaotian/antigravity-proxy](https://github.com/yuaotian/antigravity-proxy)**（`BSD-2-Clause`）：`tools/AntigravityProxy/` 的免 TUN `version.dll` 进程级代理方案源自该项目；本仓库仅包含外围自愈校准、TUN 冲突隔离与上游校验脚本，代理 DLL 本体需运行脚本自动从原仓库 Releases 拉取。
- **[jgraph/drawio-desktop](https://github.com/jgraph/drawio-desktop)**（`Apache-2.0`）：`tools/drawio-helper/` 调用本地官方 Draw.io Desktop 客户端的无头 `--export` / `--normalize` 能力实现矢量图表导出。
- **[K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills)**（`MIT` / K-Dense Inc., `arXiv:2609.00065`）：推荐使用其 `paper-lookup` 技能连接 18 个开放学术接口实现真 DOI 校验（仓库内未打包其代码，建议按 `BOOTSTRAP.md` 单目录稀疏安装）。
- **[Doc2X / `@noedgeai-org/doc2x-cli`](https://doc2x.noedgeai.com/help/zh-cn/api/doc2x-cli.html)**：`tools/dsh-review/` 集成其官方 CLI 完成科研 PDF/图片的 Markdown + LaTeX 预解析与 `--reuse` 缓存复用。
- **[python-pptx](https://github.com/scanny/python-pptx)**（`MIT`）：`scripts/ppt_helper.py` 基于其实现 PPTX 编程生成与 OpenXML 拼写红线清理。
- **[yanggoumao2/paperscroll](https://github.com/yanggoumao2/paperscroll)**（`MIT`）：`scripts/cloud-journal-tracker/glance.py` 与刷卡双模交互借鉴并适配自其规则摘要拆句（Problem/Method/Result）与阅读界面设计。
- **[AnxForever/stylekit](https://github.com/AnxForever/stylekit)**（`MIT`）：`scripts/cloud-journal-tracker/templates/index.html` 借鉴并融入其 `Glassmorphism`（玻璃拟态控件）与 `E-Ink`（电子纸阅读主题）设计变量。
- **DeepSeek Harness (`dsh`)**：`tools/dsh-review/` 借助其官方无头只读模式完成跨模型交叉审稿；`configs/dsh/desktop/package.json` 中记录了原桌面端按需安装的实验市场与人格扩展包名（`@deepseek-ai/dsh-experimental-plugin-market-bundle`、`Xilin3/dsh-prompt-persona`）。
- **Crossref REST API / OpenAlex API / Europe PMC API & Google Apps Script `LanguageApp`**：为 `scripts/cloud-journal-tracker/` 与 `scripts/gas_notebooklm_sync.js` 提供零 LLM Token 顶刊摘要抓取与双语翻译基础设施。
- **推荐搭配的第三方插件与生态项目（需按各自仓库说明自行安装）**：
  - **[zou172866/agy-cmd](https://github.com/zou172866/agy-cmd)**：Antigravity 桌面端自动路由与防卡壳/防停机调度插件
  - **[RMvdesi/obsidian-prism](https://github.com/RMvdesi/obsidian-prism)**（`GPL-3.0`）：Antigravity 光学主题、思考过程翻译与按需界面本地化套件
  - **[Tavotto/Tavotto](https://github.com/Tavotto/Tavotto)**（`GPL-3.0`）：论文统计图（matplotlib）桌面端交互微调与出版规范预检工具（接入后由软件自动写入 `tavotto-figure` Skill，本仓库未包含其技能文件）
  - **[msitarzewski/agency-agents](https://github.com/msitarzewski/agency-agents)** & **[catyyy/everything-antigravity](https://github.com/catyyy/everything-antigravity)**：角色提示词与扩展参考仓库
  - **[Koimsurai/Arke](https://github.com/Koimsurai/Arke)**、[Clash Verge Rev](https://github.com/clash-verge-rev/clash-verge-rev)、[Zotero](https://www.zotero.org/) + **[ZotMoov](https://github.com/wileyyugioh/zotmoov)**、[Obsidian](https://obsidian.md/)
