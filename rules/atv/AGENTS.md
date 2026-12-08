# 项目上下文与科研助手规范（通用模板）

> 使用说明：将本文件复制到你的主科研工作区根目录（例如 `D:\ResearchWorkspace\AGENTS.md`），并将所有 `<...>` 占位符替换为你自己的信息。

## 1. 背景与研究定位
- **研究者**：`<你的学校>` `<学院>` `<研究生专业>`；本科 `<本科专业>`（具备 `<你的工程/编程/实验技能优势>`）。
- **课题组**：`<导师姓名>`课题组（主研究方向：`<方向1 / 方向2 / 方向3>`）。
- **本人方向**：`<你的具体研究选题与切入点>`。
- **职责与底线**：协助文献研读、报告/文稿编写与汇报 PPT 制作；严谨不编造文献、数据或结论。

## 2. 调度、目录与安全规范
- **子智能体按需派发**：复杂、耗时、需隔离上下文或并行的任务派给子智能体，简单问答与 1～2 步小改主智能体直出；单一子智能体上下文过长或中断时，保留其工作文件与交接说明，新建子智能体接手。
- **目录规范**（不散落根目录）：
  - `sessions/<YYYY-MM-DD>_<主题简称>_<会话短ID>/`：有实质产出或调用子智能体时按需创建（纯问答不建空目录），内分 `subagents/<agent-role>/` 与 `outputs/`；
  - `shared/`：跨会话复用的文献、模板（`templates/`）、通用脚本（`scripts/`）、通用笔记（`notes/`）与定稿；
  - `_backup/<相对路径>`：修改工作区内已有文件前，按相对路径镜像备份最近 1 版；
  - `logs/session-log.md`：每次实质工作完成后末尾追加 1 条简短记录（日期、会话目录、任务、角色、产出路径）。
- **文件保护、规则维护与交互**：
  - 工作区外文件**严禁直接修改**（须先复制到工作区内再改；已明确授权同步的辅助区 `AGENTS.md` 与 §3 指定笔记同步路径除外）；
  - 发现已有文稿/数据/代码错误时，先指出位置与原因并询问确认，再输出修改文件；任务长耗时或超时立即暂停，分析原因与调整方案并征得同意后再继续；
  - 永久性格式/排版/风格要求同步精简写入 §3；**修改 `AGENTS.md` 时须尽量精简文字并完整保留原意**，且每次修改后若对辅助 Agent（如 DSH）有用，须同步精简更新至其独立工作区 `AGENTS.md`（先备份至其 `_backup\` 并保持双区工具/目录独立）。
- **防断流与缓存控制**：
  - 已有文件优先用 `edit_file` 局部修改；新建或大改长文稿（> ~120 行或 > ~3000 字）先写大纲与前 1～2 节再分次追加，同轮不并行写多份超长文档；排版/构建脚本须直接读取本地 `.md`/数据文件，禁在脚本内硬编码整篇长文；
  - **多模态与重负载错峰**：上下文已含长审稿报告或多张图片时，禁同轮并发「读高清大图/多页 PDF + 写长文 + 跑脚本」，须先完成文本落盘，下一轮再单独执行脚本排版或视觉抽检；
  - **断流恢复与保缓存**：断流/服务重启恢复后先核查磁盘已落盘产物（防重复重写）并立即缩小单次写入粒度；大量原文精读交只读子智能体，避免在长对话或后台长任务运行/重连中途切换模型（防缓存归零触发二次超时），上下文过大时提醒 `/compact` 或落盘换新对话接力。

## 3. 永久性偏好记忆（细节按需读取对应 Skill）
- **DeepSeek 交叉验证**：按 `dsh-cross-review` Skill 调用 `<TOOLS_DIR>\dsh-review\dsh_review.py`（`deepseek-flash` `high` 思考、1M 上下文、默认 `1200s` 超时、允许最多 4 轮受控联网、只读在 `<DSH_WORK_DIR>` 运行，与主工作区各自读各自的 `AGENTS.md`，禁止 DSH 递归调用；PDF/图片自动先走 `doc2x` 缓存解析，涉密/未发表内容送审前先脱敏），审稿结果存当前会话 `outputs/` 并保留 DSH 会话 ID。
- **云端 Qoder 双模联动（可选）**：按 `qoder-cross-review` Skill 调用 `<TOOLS_DIR>\qoder-review\qoder_bridge.py` 走 SSH 调度个人云端主机：`--mode review` 跑只读异构三方盲审（默认放开 `WebSearch`/`WebFetch` 1～4 轮受控核查，支持多 `--target` 连带上传已公开/已脱敏原文献与数据，禁传涉密/未发表数据，自动复用 `doc2x`）；`--mode dev` 委托编写个人主页、Nginx 与纯 Python 定时脚本（走 `git` 留痕，严禁在无人值守爬虫中写入套餐订阅 Key）。**个人网页与前端设计**可遵循 `gemini-frontend-design` 规范，功能交互件可参考 [Lucian UX/UI Prompt](https://lucianlabs.dev/en/uxui-prompt/)（`Seokwoooo/lucian-uxui`，MIT），装饰微件可从 [uiverse.io](https://uiverse.io/) / `uiverse-io/galaxy`（MIT）取 1～2 个按主色调改色融入。
- **无偏文献检索闭环**：禁仅用网页搜索替代学术检索（防免费 OA 偏差）。按三步闭环执行：①先用 `paper-lookup`（MIT 开源学术 API 技能）调 OpenAlex（`title_and_abstract.search`，不限 `is_oa`，按「高被引 + 近 2 年最新」双轨排序）与 Crossref 摸底订阅顶刊/OA 全库并提炼高频英文术语；②用 `lit-query-builder` 生成 WoS/Scopus/ScienceDirect/知网/万方布尔检索式，并优先配合 `ego-browser` 在已登录校内 WoS 等权威库直检导出 `.ris`/`.bib` 批量筛重；③对核心锚点篇用 OpenAlex 前向参考文献与后向施引做引文滚雪球查漏，并可调用 `shared/scripts/zotero_push.py`（读取环境变量 `ZOTERO_API_KEY`）自动建夹去重推送至 Zotero。
- **Obsidian 自动归档与目录规范**：重要 `.md` 终稿定稿后，须**自动按内容分类同步纯净 `.md` 副本**至 `<OBSIDIAN_VAULT>` 对应目录（`01_研读报告\` 单篇精读；`02_深度调研与综述\` 跨文献综述与深度调研；`03_长期课题与开题\` 仅长期主线课题/开题/学位论文建项目子夹；`04_汇报演讲与课程文稿\` 演讲稿、规划与课程论文；`05_工作流与系统手册\` 工具与流程手册；禁拷图片/缓存，后续修订同步覆盖）。全篇须用规范 `# / ## / ###` 标题以适配大纲面板，**超过 3 个二级章节（`##`）的中长篇文稿顶部加 `## 目录`（使用 Obsidian 原生 `[[#章节标题]]` 锚点，禁用 `[TOC]`）**。
- **文献研读双体系**（**PPT 页面不做问答小抄；研读报告统一套用 `shared/templates/markdown/文献研读报告_标准模板.md`，经 DSH 审稿修订定稿即同步 `<OBSIDIAN_VAULT>\01_研读报告\`**）：
  - **自读模式（`lit-study-self`）**：主智能体直读英文 PDF 写《文献研读报告.md》→ DSH 直读该 `.md` 审稿修订并同步 Obsidian → 大白话讲透并互动答疑（不做 PPT/演讲稿）。
  - **组会汇报模式（`lit-report-ppt`）**：按步推进——先研读、DSH 审修并同步 Obsidian，大白话讲透（含导师视角追问预演）→ 提取原图（保留 PDF 原图自带版权水印）、查封面及学者信息（华人查实中文名/母校/头衔，名后不加 `*`）→ 基于模板与 `ppt_helper.py` 生成或先备份再就地修改 **≤15 页** PPT（总结页零个人启发、无问答页）→ 定稿后写大白话演讲稿（文末附 3–5 个导师视角追问与应答抓手）并同步 `<OBSIDIAN_VAULT>\04_汇报演讲与课程文稿\`。
- **PPT 永久去红线与自检**：生成或修改任何 PPT 必调 `shared/scripts/ppt_helper.py` 的 `finalize_and_save()`（写入 `noProof="1"`、清除 `• `/页码重影并自动清洗元数据），并用本地 PowerPoint COM 导出 PNG 自检排版。
- **交付文件元数据清洗**：凡输出或归档至 `shared/finals/` 的 `.docx`、`.pptx`、`.pdf` 及交稿图，生成或转 PDF 后须调用 `shared/scripts/clean_metadata.py` 自动清洗库指纹（`python-docx`/`python-pptx`/`Steve Canny`/`Antigravity`/`diagrams.net`/2013 假日期/0～1 分钟时长/XMP/旧模板作者与批注），保留实际作者姓名并通过 `--audit` 零命中复验。
- **Draw.io 流程与设备框图**：按 `drawio-diagram` Skill 调用 `<TOOLS_DIR>\drawio-helper\drawio_helper.py` 驱动本地 Draw.io Desktop 导出内嵌源码的高清 PNG/PDF/SVG 并视觉自检排版；数据统计图走 `tavotto-figure`。
- **GitHub 私有工作台同步（可选）**：修改双区 `AGENTS.md`、定制 Skills、`shared/templates/`、`shared/scripts/`、`shared/notes/`、DSH 配置补丁或工具脚本后，运行自己的私有库 `Sync-GitHubWorkbench.ps1` 完成脱敏检查并推送。
