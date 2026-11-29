# Research Agent Workbench

面向高校研究生与科研团队的可复现 AI 科研工作台模板仓库（已完全脱敏，不含个人隐私、学校导师信息或凭证）。涵盖 **文献检索 → 文献库与多端零冲突同步 → 标准化精读与汇报 → 多模型交叉审稿 → 制图与顶刊雷达** 完整闭环。

> 全链路详细配置与协同流程见 [工作流指南](notes/WORKFLOW_GUIDE.md)；新手新机部署步骤见 [环境部署指南](BOOTSTRAP.md)。

---

## 一、目录结构

- [`rules/`](rules/)：Antigravity 主工作区与 DeepSeek Harness（DSH）只读审稿区的通用规范模板（含 `<...>` 占位符）。
- [`skills/`](skills/)：可直接挂载的自定义技能：
  - `lit-query-builder`：多数据库（WoS / Scopus / ScienceDirect / CNKI / 万方）规范布尔检索式构建与一键直达链接生成；
  - `lit-study-self`：日常文献精读（自读模式 + 同步 Obsidian）；
  - `lit-report-ppt`：组会文献汇报（精读 + 原图提取 + ≤15 页去红线 PPT + 口语化演讲稿）；
  - `dsh-cross-review`：本地 DeepSeek 只读交叉审稿调度；
  - `qoder-cross-review`：可选云端 Qoder CLI 异构盲审与纯 Python/网页开发代理；
  - `drawio-diagram`：Draw.io Desktop 矢量工程图/流程图自动排版与视觉自检。
- [`templates/`](templates/)：
  - `文献研读报告_标准模板.md`：统一研读结构（〇 基本信息 ～ 十一 参考文献 + 附：个人笔记）；
  - `ppt_helper.py`：基于 `python-pptx` 的去拼写红线（`noProof="1"`）、项目符号与页码修正常用库。
- [`tools/`](tools/)：
  - `dsh-review/dsh_review.py`：DSH 无头模式交叉审稿封装（支持 `doc2x` PDF/图片预解析）；
  - `drawio-helper/drawio_helper.py`：Draw.io XML 校验与高清 PNG / 矢量裁剪 PDF/SVG 导出；
  - `qoder-review/qoder_bridge.py`：SSH 远程调度云端 Qoder CN CLI（全参数支持环境变量覆盖）；
  - `AntigravityProxy/`：本地代理辅助脚本。
- [`scripts/`](scripts/)：
  - `cloud-journal-tracker/`：零 LLM Token 消耗的 24/7 纯 Python 顶刊目录与学科新闻追踪器；
  - `gas_notebooklm_sync.js`：Google Apps Script 免费内置翻译并将云端简报静默同步至 Google Docs（供 NotebookLM 读取）；
  - `Pull-CloudJournals.ps1`：一键通过 SSH/SCP 将云端月度论文归档拉回本地。
- [`notes/WORKFLOW_GUIDE.md`](notes/WORKFLOW_GUIDE.md)：五阶段通用科研工作流说明与多端零冲突（Zotero / ZotMoov / Obsidian / Google Drive）配置要点。
- [`Sync-GitHubWorkbench.ps1`](Sync-GitHubWorkbench.ps1)：从本地实操工作区自动脱敏扫描并同步模板的 PowerShell 脚本。

---

## 二、真实文献检索依赖（`paper-lookup` 按需安装）

为避免 AI 编造 DOI 与参考文献，建议配合 MIT 开源项目 [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills) 中的 `paper-lookup` 技能使用（覆盖 OpenAlex、Crossref、Europe PMC、PubMed、arXiv、Semantic Scholar 等 18 个开放接口）。

> **Token 优化提示**：切勿整库安装上百个无关技能，推荐使用 Git `sparse-checkout` 仅拉取 `skills/paper-lookup` 单目录；并申请免费的 `OPENALEX_API_KEY` 写入系统环境变量。详见 [BOOTSTRAP.md](BOOTSTRAP.md)。

---

## 三、快速启用

1. 按 [BOOTSTRAP.md](BOOTSTRAP.md) 在本机建立工作目录并复制 `rules/`、`skills/`、`templates/`、`tools/`。
2. 将 `rules/atv/AGENTS.md` 和 `rules/dsh/AGENTS.md` 中的 `<...>` 占位符替换为你的研究方向、课题组与本地路径。
3. （可选）参考 `scripts/cloud-journal-tracker/README.md` 与 `notes/WORKFLOW_GUIDE.md` 部署 24/7 顶刊雷达和 NotebookLM 双语自动喂料。
4. 若你维护了自己的工作区并回馈通用改进，运行 `Sync-GitHubWorkbench.ps1` 前务必人工检查公开仓库 diff，确保零个人隐私与凭证。

---

## 四、致谢与开源引用（Credits）

- [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills)（MIT License，K-Dense Inc. / `arXiv:2609.00065`）：`paper-lookup` 开放学术 API 检索技能；
- [drawio (jgraph/drawio)](https://github.com/jgraph/drawio)：本地矢量绘图与命令行导出支持；
- [python-pptx](https://github.com/scanny/python-pptx)：PPTX 编程生成与 XML 拼写红线清理基础；
- Crossref REST API、OpenAlex API、Europe PMC API 与 Google Apps Script `LanguageApp`：零 LLM Token 顶刊摘要抓取与双语翻译基础设施。
