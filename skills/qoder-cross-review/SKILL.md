---
name: qoder-cross-review
description: 通过 SSH 调用云端 Linux 主机上的 Qoder CLI 执行两类协同任务（可选组件）：① 只读异构三方盲审（review 模式，复用 doc2x 解析并隔离于独立只读目录）；② 个人网页、Nginx 与纯 Python 定时脚本开发（dev 模式，工作于远端 Git 工作区并带 git diff 回传）。
---

# 云端 Qoder 双模协同工作流（可选增强模块）

## 前置与边界
- 远端环境：通过免密 SSH 连接你自己的云端 Linux 主机（SSH 别名可通过环境变量 `QODER_SSH_HOST` 指定）。
- 本地桥接脚本：`<TOOLS_DIR>\qoder-review\qoder_bridge.py`。
- **按需审稿清单**：执行论文/方案三方盲审或投稿前质检时，可参考 `%USERPROFILE%\.gemini\config\skills\dsh-cross-review\references\review_checklist.md` 的四维审稿视角与销号复核规则。
- **云端脱敏红线（送审前必查）**：公网云端 API 及云服务器均属外部环境。**未发表核心实验数据、导师课题未公开细节、专利交底书或涉密内容禁止直接上传**；三审前须先在会话 `outputs/` 下生成脱敏副本再调用。
- **套餐合规边界**：可按需交互开发或生成云端 `cron`/`systemd` 脚本，但生成的无人值守定时爬虫/后台脚本**必须走纯 Python/Shell**，禁止硬编码写入订阅套餐 Key 跑高频后台抓取。

## 模式一：第三方只读盲审（`--mode review`）
用于充当主控模型与本地 DSH（DeepSeek 二审）之外的**异构第三视角审阅**。
1. 将审稿指令写入 `<session-dir>\outputs\qoder_prompt.txt`（UTF-8）。
2. 执行（支持多次 `--target` 连带上传原文献/原数据供 `Read` 对照，前提是已发表或已脱敏）：
   ```powershell
   python "<TOOLS_DIR>\qoder-review\qoder_bridge.py" --mode review --session-dir "<WORKSPACE_DIR>\sessions\<当前会话文件夹>" --target "<已脱敏待审稿>" --target "<对照原文献PDF或数据>" --prompt-file "<WORKSPACE_DIR>\sessions\<当前会话文件夹>\outputs\qoder_prompt.txt"
   ```
3. 脚本自动复用 `dsh_review.py` 的 `doc2x` SHA-256 缓存预处理 PDF/图片（转为轻量 Markdown 后快速上传，原始数据文件亦可通过 `scp` 上传），上传至远端隔离审阅目录后以 `--permission-mode dont_ask --allowed-tools Read,Glob,Grep,WebSearch,WebFetch --disallowed-tools Write,Edit,MultiEdit,Bash,...` 纯只读执行并自动清理临时上传文件；默认允许 1～4 轮受控联网核查（追加 `--no-search` 可切回纯离线），将 `[致命/必改]` / `[建议优化]` / `[存疑待核]` 报告回传保存至 `<session-dir>\outputs\qoder-review_*.md`。

## 模式二：云端个人网页与定时脚本开发（`--mode dev`）
用于委托云端 CLI 在远端 `/root/workspace` 内搭建个人网站、配置 Nginx（含 `nginx -t` 校验）或编写轻量纯 Python 定时脚本：
```powershell
python "<TOOLS_DIR>\qoder-review\qoder_bridge.py" --mode dev --session-dir "<WORKSPACE_DIR>\sessions\<当前会话文件夹>" --prompt-file "<WORKSPACE_DIR>\sessions\<当前会话文件夹>\outputs\qoder_dev_prompt.txt"
```
- 可按 `--model <model-id>` 显式指定模型，或 `--qoder-session-id "<id>"` 续接同一云端对话；
- 执行结束自动采集远端 `git status -s` 与 `git diff --stat` 一并写入本地回执，主智能体再核对或拉回验证。
