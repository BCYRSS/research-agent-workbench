---
name: lit-sweep-zotero
description: 无偏科研文献全库摸底、校内 WoS 自动导出、引文滚雪球与 Zotero 自动建夹入库闭环助手。串联 paper-lookup（OpenAlex/Crossref 无偏双轨）、lit-query-builder、ego-browser 校内库导出、DOI/标题合并滚雪球、Obsidian 归档与 zotero_push.py 自动推送。触发词：文献摸底、系统检索、全库筛查、去WoS导出、引文滚雪球、推送到Zotero、整理Zotero文件夹。
---

# 无偏文献全库摸底与 Zotero 入库（`lit-sweep-zotero`）

定位：**消除免费 OA 期刊偏倚，4 步完成「OpenAlex 全库摸底 → 校内 WoS 实跑导出 → 引文滚雪球与归档 → Zotero Web API 自动入库」**，不编造 DOI/被引数，不绕过登录/验证码，不直改 `zotero.sqlite`。

---

## 标准 4 步执行闭环

### 1. 无偏元数据摸底（`paper-lookup`）
- **严禁仅用普通网页搜索替代学术检索**（网页搜索极易偏重免费 OA 刊，遗漏 ACS/Elsevier/IEEE/Wiley/Nature Portfolio 订阅顶刊）。
- 使用 `paper-lookup` 调 OpenAlex `filter=title_and_abstract.search:...`（**不设 `is_oa` 过滤**）按专题分轨查询，并行抓取**高被引（`cited_by_count:desc`）+ 近 2 年新作（`publication_date:desc`）**；配合 Crossref 核验真 DOI、订阅状态与高频英文术语，记录精确命中总数与检索日期。
- Windows PowerShell 5.1 传含中文/复杂引号的 Python 脚本时，使用 `@' ... '@ | python -` 或独立 `.py` 文件，避免 `python -c` 引号拆裂或乱码。

### 2. 构式与校内 WoS 自动导出（`lit-query-builder` + `ego-browser`）
- 按 `lit-query-builder` 语法规则生成 WoS/Scopus/ScienceDirect/知网/万方标准布尔检索式。
- 请用户在 `ego-browser` 中登录校内 Web of Science；之后接管用户已登录的 WoS 标签页（在 PowerShell 5.1 下写 UTF-8 `.mjs` 文件并用 `ego-browser nodejs -e "await import('file:///...')"` 运行）：
  - 进入 **Advanced Search → Query Builder** 运行核心检索式与扩展检索式；
  - 通过 **Export → RIS → Records from 1..N → Full Record** 导出 `.ris` 至当前会话 `outputs/`；
  - 遇登录、2FA 或 CAPTCHA 立即调用 `await task.handOff()` 交由用户手动处理；导出完毕调用 `await task.release(label)` 与 `await task.handOff()` 保留用户会话。

### 3. 合并去重、引文滚雪球与三轨归档
- **合并去重**：按小写去前缀 DOI（回退归一化标题）合并 OpenAlex、WoS `.ris` 与已有锚点，优先保留 WoS `.ris` 完整卷期页码与摘要。
- **引文滚雪球**：选取 3–4 篇核心锚点 DOI，通过 OpenAlex 查询后向施引（`cites:<id>`）与前向关键参考文献（`referenced_works`），补齐关键词漏网的奠基作与最新追随研究。
- **分级推荐与三轨归档**：按 Tier 1（精读/汇报首选）→ Tier 4（高被引综述基座）输出结构化总表 `.md`（顶部加 Obsidian `[[#...]]` 目录，禁用 `[TOC]`），同步至：
  1. `sessions/<当前会话>/outputs/`
  2. `<WORKSPACE_DIR>\shared\finals\<专题目录>/`
  3. `<OBSIDIAN_VAULT>\02_深度调研与综述\<专题>\`（并补录 `00_ATV总导航.md`）

### 4. Zotero 自动建夹与批量入库（`zotero_push.py`）
- 统一调用 `<WORKSPACE_DIR>\shared\scripts\zotero_push.py`（自动读取 `ZOTERO_API_KEY` + Windows `HKCU\Environment` 注册表兜底，**严禁在对话或日志回显 Key**）。
- **先干跑后实推**：先跑 `--dry-run` 确认去重条数、`itemType` 映射（期刊/会议/章节/学位论文字段隔离）与 `Validation Errors: 0` 再实推：
  ```powershell
  # 推送核心精选（支持 --parent "A/B" 多级建夹与 --filter-dois-file 筛选）
  python <WORKSPACE_DIR>\shared\scripts\zotero_push.py --ris <wos1.ris> <wos2.ris> --json <merged.json> --filter-dois-file <core_dois.txt> --parent "主课题/<细分方向>" --collection "01_核心必读精选" --tag "核心必读"

  # 推送 WoS 去重全集（库内已存在条目自动关联分类，不重复新建）
  python <WORKSPACE_DIR>\shared\scripts\zotero_push.py --ris <wos1.ris> <wos2.ris> --parent "文献整理全集" --collection "<专题>_WoS全集" --tag "WoS-2026"
  ```

---

## 个人 Zotero 分类树与同步红线

- **四块骨架规范**：
  - `主课题/<细分方向>/01_核心必读精选`、`02_...`、`03_...`、`04_...`（**仅三级子夹加数字排序**，其余分类不加数字前缀）
  - `文献整理全集/<专题>_WoS全集`（**不加日期前缀**）
  - `组会期刊目录分享`（按期汇报目录流水区，不污染主课题库）
  - `参考书籍`（教材/专著/技术手册）
- **同步与空间红线**：纯题录/分类/纯文本笔记同步无限免费；PDF 附件继续外移至 `<ZOTERO_PDFS_DIR>` 走链接附件同步，避免占用官方 300 MB 附件配额。
