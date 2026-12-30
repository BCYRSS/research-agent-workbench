---
name: dsh-cross-review
description: 使用本地 DeepSeek Harness (dsh headless) 在只读模式下对科研文献分析、报告、方案、PDF/图片或代码进行跨模型交叉审稿；自动调用 doc2x 预解析 PDF/图片、流式防卡死、将结果保存到当前对话专属文件夹，并保留 DSH 会话 ID 以便用户在 DSH 桌面端继续对话。
---

# DeepSeek Harness 交叉验证工作流

## 前置条件
- 已配置 `<USER_HOME>\.dsh\profiles\headless\cordis.patch.yml`（`provider: deepseek-official`、`model: deepseek-flash`、`reasoningEffort: high`，默认开启 1M 上下文 `contextWindow: 1048576`）。
- 助手脚本位于 `<TOOLS_DIR>\dsh-review\dsh_review.py`（默认工作区为 `<DSH_WORK_DIR>`，与 Antigravity 的 `<WORKSPACE_DIR>` 各自读取自己的 `AGENTS.md`，互不干扰且防递归）。
- **按需参考清单**：撰写深度审稿/投稿前质检 `review_prompt.txt` 或复核修订闭环时，先读 `references/review_checklist.md`（含四维审稿视角、Devil's Advocate 挑刺、AI 腔/格式预检及证据门控）。

## 执行步骤

1. **云端脱敏红线检查（送审前必查）**：
   - DSH 走 DeepSeek 云端 API，且 PDF/图片预处理会上传至 Doc2X。**未发表核心实验数据、导师课题未公开细节、专利交底书或涉密内容禁止直接送审**；确需分析时须先在当前会话 `outputs/` 下生成脱敏副本后再送审。
2. **确定当前对话专属目录并写入提示词文件**：
   - 按工作区 `AGENTS.md` 规范使用当前会话目录 `<WORKSPACE_DIR>\sessions\<YYYY-MM-DD>_<主题简称>_<会话短ID>\`。
   - 为避免 PowerShell 引号/换行转义问题，**优先**将审稿要求写入 `<session-dir>\outputs\review_prompt.txt`（UTF-8），再通过 `--prompt-file` 传入（短句可用 `--prompt`）。
3. **二进制文件自动预处理（默认开启）**：
   - 传入 `.pdf`、`.png`/`.jpg`/`.jpeg`/`.bmp`/`.gif` 时，`dsh_review.py` 会自动调用本机 `doc2x` CLI 解析为含 LaTeX 公式和完整表格的 Markdown，并按 SHA-256 缓存在 `<session-dir>\outputs\.doc2x_cache\`（支持 `--reuse` 复用，不重复扣页数）；传 `--skip-doc2x` 可关闭。
   - 传入 `.docx`/`.pptx` 时默认直接用 `python-docx`/`python-pptx` 提取结构化文本与 PPT 备注；若内含大量公式截图或扫描表，可追加 `--office-via-doc2x` 先经本地 Office COM 转 PDF 再走 `doc2x` 解析。
4. **调用助手脚本（流式监听 + 默认 1200s 超时 + 分级结构输出）**：
   ```powershell
   python "<TOOLS_DIR>\dsh-review\dsh_review.py" --session-dir "<WORKSPACE_DIR>\sessions\<当前会话文件夹>" --target "<待审文件绝对路径>" --prompt-file "<WORKSPACE_DIR>\sessions\<当前会话文件夹>\outputs\review_prompt.txt"
   ```
   - 常用参数：
     - `--dsh-session-id "<session-id>"`：接续同一轮 DSH 会话继续追问；
     - `--timeout 1200`：流式超时保护（秒，默认 `1200`，`0` 为不限），超时仍保留 `dsh_session_id` 便于接续；
     - **受控联网（默认开启）**：严禁调用 `skill` 与乱翻无关文件，但允许对存疑 DOI/物性/仪器指标做**最多 4 轮**（每轮 ≤3 词）联网核查；若需极速纯本地离线审阅，可追加 `--no-search` 关闭联网；
     - `--out-name "<自定义文件名>.md"`：指定输出报告文件名；
     - `--raw-prompt`：跳过自动附加的「跳过 `<DSH_WORK_DIR>\AGENTS.md` 初始化 + 三级分级格式」前置说明。
5. **交付与闭环处理**：
   - 脚本默认要求 DeepSeek 按 **`[致命/必改]`、`[建议优化]`、`[存疑待核]`** 三级输出审稿意见并附位置定位；
   - 主智能体对照报告核实后：遇到 `[致命/必改]` 涉及方法学、数据、结论改动时先向用户指出并确认再改，排版/错字等轻微问题可直接局部 `edit_file` 修复；
   - 附上报告路径与 **DSH 会话 ID**（可在 DSH 桌面端 `<DSH_WORK_DIR>` 继续对话），并追加记录到 `<WORKSPACE_DIR>\logs\session-log.md`。
