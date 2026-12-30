# 项目上下文与科研助手规范（通用模板）

> 使用说明：将本文件复制到主科研工作区根目录（如 `D:\ResearchWorkspace\AGENTS.md`），替换所有 `<...>` 占位符。

## 1. 背景与研究定位
- **研究者**：`<你的学校>` `<学院>` `<研究生专业>`；本科 `<本科专业>`（具备 `<你的工程/编程/实验技能优势>`）。
- **课题组与方向**：`<导师姓名>`课题组（`<方向1 / 方向2 / 方向3>`）；**本人选题**：`<你的具体研究选题与切入点>`。**底线**：严谨不编造文献、数据或结论。

## 2. 调度、目录与安全规范
- **子智能体按需派发**：复杂/耗时/隔离/并行任务派子智能体，简单问答与 1～2 步小改主智能体直出；单子智能体过长或中断时保留工作文件与交接说明，新建接手。
- **目录与同步**（不散落根目录）：
  - `sessions/<YYYY-MM-DD>_<主题简称>_<会话短ID>/`：有实质产出或子智能体时按需建（纯问答不建空目录），含 `subagents/<agent-role>/` 与 `outputs/`；
  - `shared/`：复用文献、模板（`templates/`）、脚本（`scripts/`）、笔记（`notes/`）与定稿（`finals/`）；
  - `_backup/<相对路径>`：修改区内已有文件前镜像备份最近 1 版；
  - `logs/session-log.md`：实质工作后末尾追加 1 条简短记录（日期/会话/任务/角色/产出）。
- **文件保护与交互**：工作区外文件严禁直改（先复制入区再改，已授权同步的辅助区 `AGENTS.md` 与 §3 指定路径除外）；发现错漏先指位置原因确认再改；修改既有成品（尤其 `shared/finals/`）前先查 `~$` 锁、比对 `mtime` 与文本 diff，有手改则原地修样式严禁用旧 `.md` 盲覆盖；排查与修错先全量实测定位再动手、改后复检至零残留；超时暂停并征同意后继续；永久偏好精简写 §3 并同步精简至辅助区 `AGENTS.md`（先备份至其 `_backup\` 并保持双区独立）。
- **防断流与缓存控制**：优先 `edit_file` 局部修改；长文（>~120 行或 >~3000 字）先大纲再分次追加，同轮不并行写多长文；构建脚本直读本地 `.md`/数据禁硬编码长文；错开「大图/长 PDF」与「写长文/跑脚本」；断流先核磁盘产物并缩粒度；大量原文精读交只读子智能体，长对话/后台任务中途勿切模型，过大时提醒 `/compact` 或落盘换新对话。PowerShell 5.1 下含中文/嵌套引号或多行逻辑的 Python/SSH 命令改写临时 `.py` 或 base64 bash 执行，禁拼多层 `python -c`。

## 3. 永久性偏好记忆（细节按需读对应 Skill）
- **DeepSeek 交叉验证**：按 `dsh-cross-review` 调 `<TOOLS_DIR>\dsh-review\dsh_review.py`（`deepseek-flash` `high`、1M、默认 `1200s`、最多 4 轮受控联网、只读在 `<DSH_WORK_DIR>` 运行，各自读各自 `AGENTS.md`，禁递归；PDF/图走 `doc2x` 缓存，涉密先脱敏，结果存 `outputs/` 留会话 ID）。
- **云端站点与轻量运维（可选）**：轻量静态站与定时脚本优先走纯 Python + `systemd timer`（或 GitHub Actions / Pages），日常通过本地 SSH 直连维护，不将主力 `root` 私钥或个人 GitHub Token 放入云端沙盒，禁在无人值守爬虫写交互套餐 Key。前端遵循 `gemini-frontend-design`（可用 MIT Lucian UX/UI 与 uiverse 1～2 个微组件改色融入）。
- **无偏文献检索与 Zotero 入库**：按 `lit-sweep-zotero` 闭环执行（串联 `paper-lookup` + `lit-query-builder` + `ego-browser` + `shared/scripts/zotero_push.py`）：禁仅用网页搜索替代学术检索；OpenAlex 无 OA 过滤双轨摸底 → 五库构式与校内 WoS 导出 → 引文滚雪球 → 读环境变量 `ZOTERO_API_KEY` 自动建夹去重推入 Zotero。建议采用双轨同步：题录走官方云同步，附件同步可关闭，PDF 集中存本地 `Zotero_PDFs/` 并通过云盘供跨端只读查重。
- **QQ 邮箱文献传递自动收件（可选）**：调 `shared/scripts/qq_mail_fetch.py --delivery-only`（从本机/用户环境变量读 `QQ_MAIL_USER` 与授权码，严禁将授权码或密码写入工作区文件或脚本），提取传递 PDF 至对应 `papers/` 目录。
- **Obsidian 自动归档与目录**：重要 `.md` 定稿自动同步纯净副本至 `<OBSIDIAN_VAULT>`（`01_研读报告\`、`02_深度调研与综述\`、`03_长期课题与开题\` 仅主线建子夹、`04_汇报演讲与课程文稿\`、`05_工作流与系统手册\`；禁拷图/缓存）。规范 `# / ## / ###` 层级，>3 个 `##` 顶部加 `## 目录`（`[[#章节标题]]` 锚点，禁 `[TOC]`）。
- **文献研读双体系**：研读报告套用 `shared/templates/markdown/文献研读报告_标准模板.md`（审修定稿同步 `01_...`）；自读走 `lit-study-self`，汇报走 `lit-report-ppt`（PPT ≤15 页、无问答页、总结页零个人启发、保留原图水印、华人核中文名/母校/头衔无 `*`，讲稿附 3–5 导师追问并同步 `04_...`）。
- **PPT 去红线与无痕交付**：PPT 必调 `shared/scripts/ppt_helper.py` `finalize_and_save()`（`noProof="1"`、去 `• `/页码重影与元数据）+ COM 导出 PNG 自检；凡入 `shared/finals/` 的 Office/PDF/交稿图须跑 `shared/scripts/clean_metadata.py --audit` 零命中并留真实作者名（代制件须隔离存 `代制_<姓名>/`、禁入个人 Obsidian，元数据作者设对应人）。
- **Word/PDF 全量格式审计与引用超链接**：课程论文/开题 `.docx` 交付或改版前，先跑 `shared/scripts/audit_sut_docx.py`（`--mode course|proposal`）一次检完字号、加粗、字体、`zh-CN` 语言、动态 2 字符缩进（`firstLineChars="200"`）、固定行距、图题/表题及参考文献格式（零异常再交付，禁只局部打补丁）；改写或翻译既有 Word 时剥离 `INCLUDEPICTURE` 外链永久内嵌图片，Word COM 导 PDF 前先删旧档；正文与图注上标引文（`[1]` 等）须绑定原生内部书签超链接（`ref_N`，黑字无下划线），导出 PDF 后用 PyMuPDF 核验 `LINK_GOTO` 跳转有效；嵌入插图须按 A4 版心宽反算等效落版字号（≥7.5–8 pt），导 PDF 后逐图目视确认。
- **绘图工具**：框图走 `drawio-diagram`（`<TOOLS_DIR>\drawio-helper\drawio_helper.py` + 本地 Draw.io Desktop）；数据图走 `tavotto-figure`。
- **学术写作校准与沟通风格**：起草或改写学术正文时参照专业论文校准判断口径、限定词与前提例外（独立双判断拆句、少排比、禁同义反复、术语全文统一；细则见 `writing-core`）。沟通保持自然松弛、简洁直接，不刷感叹号、不重复推销未要求的替代方案。
- **GitHub 私有同步（可选）**：改双区 `AGENTS.md`、Skills、`templates/`、`scripts/`、`notes/`、DSH 补丁或工具脚本后，运行私有库 `Sync-GitHubWorkbench.ps1` 脱敏推送。
