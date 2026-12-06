# 通用研究生科研 AI 工作流全链路指南

> 本工作流面向从「查文献 → 存文件 → 精读与汇报 → 多模型交叉审稿 → 制图与提交 → 每日顶刊追踪」的完整研究生科研闭环，所有核心环节均可独立启用或按需组合。

---

## 一、全局架构图

```
[1. 精准检索]  paper-lookup (OpenAlex/Crossref/PMC) + lit-query-builder (WoS/Scopus/知网检索式)
      ↓
[2. 库与同步]  Zotero + ZotMoov (纯PDF集中目录) + Obsidian (研读笔记/regex忽略冲突) + Google Drive / 坚果云
      ↓
[3. 精读汇报]  文献研读报告_标准模板.md ──▶ lit-study-self (自读) / lit-report-ppt (≤15页汇报+ppt_helper)
      ↓
[4. 制图审稿]  drawio-diagram (框图) + tavotto-figure (统计图) ──▶ dsh-cross-review (+ 可选 qoder-cross-review 盲审)
      ↓
[5. 每日雷达]  cloud-journal-tracker (0 Token 顶刊+新闻) ──▶ Google Apps Script 双语文档 ──▶ NotebookLM
```

---

## 二、五阶段详细实操

### 阶段 1：真实文献挖掘与多库检索式构建

- **真实文献/DOI 校验**：使用 `paper-lookup`（基于 MIT 开源项目 [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills) 单技能按需安装）直接查 OpenAlex、Crossref、Europe PMC 等开放库，获取真实 DOI 与英文高频词，避免 AI 编造文献。
  - *推荐环境变量*：申请免费的 `OPENALEX_API_KEY` 写入系统环境变量，可提高速率上限。
- **多数据库布尔检索式**：用 `lit-query-builder` 将中英文检索意图转为符合 WoS（`TS=`）、Scopus（`TITLE-ABS-KEY`）、ScienceDirect（严格 `<= 8` 个布尔连接符与通配符禁区）、CNKI 知网（`SU=`）和万方的规范检索式，并生成知网/万方一键检索链接；导出 `.ris/.bib` 后可用 Python 对 `<ZOTERO_PDF_DIR>` 做题录去重。

### 阶段 2：Zotero、Obsidian 与多端零冲突同步

推荐本地单一事实源结构：

- `<ZOTERO_PDF_DIR>`（如 `D:\ResearchLibrary\Zotero_PDFs`）：通过 Zotero 插件 **ZotMoov** 将所有新入库附件自动转为**链接附件**并平铺或按年规则存放在统一纯 PDF 目录下；同步在 Zotero 高级设置里配置 `baseAttachmentPath` 为上层 `<LIB_ROOT>`，实现跨机相对路径打开。
- `<OBSIDIAN_VAULT>`（如 `D:\ResearchLibrary\Notes\Workbench`）：按内容 5 类分目录存放纯净 `.md` 终稿——`01_研读报告\`、`02_深度调研与综述\`、`03_长期课题与开题\`（仅长期主线课题建子夹）、`04_汇报演讲与课程文稿\`、`05_工作流与系统手册\`；>3 节中长篇顶部附 `## 目录`（`[[#章节]]` 原生锚点，禁用 `[TOC]`）。
  - **多端防冲突关键技巧**：若同时启用手机/桌面云同步插件（如 `sync-vault-ce`）和桌面网盘（如 Google Drive / OneDrive），务必在第三方同步插件的 `ignorePattern` 中用正则屏蔽网盘临时/冲突文件及 Obsidian 工作区缓存（如 `(^|/)\.(obsidian|trash|git)/|conflicted|\(\d+\)\.`），并将旧冲突副本移出仓库。
- **云端同步**：将 `<ZOTERO_PDF_DIR>`、`<OBSIDIAN_VAULT>` 和 `<WORKSPACE_DIR>\shared` 接入 Google Drive 桌面版镜像同步（NotebookLM 可直接挂接 Drive 中的 Google 文档与 PDF）。

### 阶段 3：标准化文献精读、组会汇报与科研制图

- **研读统一模板**：所有精读统一套用 [`templates/markdown/文献研读报告_标准模板.md`](../templates/markdown/文献研读报告_标准模板.md)（〇 基本信息 ～ 十一 参考文献 + 附：个人笔记与组会衔接；组会汇报中不混入个人感悟）。
- **双模式分工**：
  - `lit-study-self`（日常自读）：直读英文 PDF → 写报告 → DeepSeek 审稿定稿 → 自动同步纯净 `.md` 至 Obsidian 研读目录（不拷缓存图片）→ 大白话讲透。
  - `lit-report-ppt`（组会汇报）：先走完精读与 Obsidian 同步，再提取 PDF 原图（保留原图版权/页脚）→ 核实期刊封面与学者中文名/头衔 → 调用 [`scripts/ppt_helper.py`](../scripts/ppt_helper.py) 输出 `<= 15` 页无拼写红线且属性已洗白的 PPT → 用 PowerPoint COM 导图自检排版 → 写口语化演讲稿。
- **交付物自动去痕**：所有对外交付或归档的 `.docx` / `.pptx` / `.pdf` 及终稿图，统一走 [`scripts/clean_metadata.py`](../scripts/clean_metadata.py) 清洗库/Agent/假时间戳指纹并通过 `--audit` 零命中复验。
- **科研制图双通道**：
  - 流程图、机械/硬件/系统架构框图 → `drawio-diagram` + [`tools/drawio-helper/drawio_helper.py`](../tools/drawio-helper/drawio_helper.py)（导出嵌入可编辑 XML 的矢量 PDF/SVG + 高清 PNG 视觉自检）。
  - 论文统计数据图 → `tavotto-figure`（出版级宽高/字体/最小字号规范化）。

### 阶段 4：本地与云端异构多模型交叉审稿

1. **DSH 本地只读交叉审稿**（`dsh-cross-review` + `tools/dsh-review/dsh_review.py`）：由 DeepSeek（`high` 思考 + 1M 上下文 + 默认 `1200s` 超时）在独立只读目录对报告、方案、代码或 PDF（先走 `doc2x` 解析缓存）挑刺，默认允许最多 4 轮受控联网核查（`--no-search` 可关网），并保留会话 ID 供二次追问。
2. **可选云端第三视角盲审**（`qoder-cross-review` + `tools/qoder-review/qoder_bridge.py`）：通过 SSH 调度云端 Qoder CN CLI，在隔离目录 `/root/review-box` 对脱敏后的非涉密/已公开素材跑异构盲审（默认放开 `WebSearch`/`WebFetch` 1～4 轮受控核查，支持多 `--target` 连带上传原文献/数据供 `Read` 对照）；也可在 `/root/workspace` 委托编写纯 Python/网页脚本。**严禁上传未发表原始实验数据或保密材料。**

### 阶段 5：零 Token 每日顶刊雷达与 NotebookLM 自动喂料

- **低功耗云端追踪**：[`scripts/cloud-journal-tracker/`](../scripts/cloud-journal-tracker/README.md) 在云服务器以纯 Python 定时拉取 RSS + Crossref + OpenAlex/Europe PMC 摘要，产出随机 Token 保护的静态简报页与月度 `.md` 归档（0 LLM Token 消耗）。
- **Google Apps Script 免费双语入库**：[`scripts/gas_notebooklm_sync.js`](../scripts/gas_notebooklm_sync.js) 每日读取 `digest_latest.json`，用免费内置 `LanguageApp` 翻译标题与摘要，静默追加写入 Google Docs（供 NotebookLM 作为持续更新知识源；默认关闭邮件推送）。
- **本地拉取弹药库**：需要离线喂给 AI 查近月文献时，运行 [`scripts/Pull-CloudJournals.ps1`](../scripts/Pull-CloudJournals.ps1) 将月度归档拉至本地。
