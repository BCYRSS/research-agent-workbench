# 24/7 云端顶刊追踪雷达（Zero-LLM-Token Pure Python）

在低配云端 Linux ECS 上以零 LLM Token 成本运行的高覆盖期刊目录与学科动态追踪器：

- **数据来源**：RSS（优先）+ Crossref Polite Pool（全量期卷兜底）+ OpenAlex Abstracts（单摘要重建）+ Europe PMC / Crossref 摘要补全 + Google Apps Script 免费内置 `LanguageApp` 翻译。
- **静态产物**：通过 `nginx` 挂载带随机 Token 路径的静态网页、RSS `feed.xml`、`digest_latest.json` 与 `digest_latest.md`，以及按月归档 `archive/YYYY-MM.md`。
- **防泄密要求**：
  - 严禁在服务端定时脚本中配置个人套餐 LLM API Key；
  - `/etc/journal-tracker.env` 放 `JOURNAL_HUB_ROOT`、`JOURNAL_HUB_TOKEN`、`CROSSREF_MAILTO` 等环境变量，权限设为 `600`。

## 部署步骤

1. 复制 `config.example.json` 为 `config.json`，按你的课题方向替换 `journals`（期刊 ISSN）、`news_feeds` 与 `keywords` 打分权重。
2. 在云主机创建 `/etc/journal-tracker.env`：
   ```bash
   JOURNAL_HUB_ROOT=/var/www/journal-hub
   JOURNAL_HUB_TOKEN=替换为32位以上随机字符
   CROSSREF_MAILTO=your_email@example.com
   ```
3. 手动试跑一次生成静态页：`python3 tracker.py`
4. 配置 `systemd` service + timer 每小时更新（例如 `OnCalendar=hourly`），并在 Nginx 暴露 `/hub-<TOKEN>/` 静态目录（带 `X-Robots-Tag: noindex, nofollow`）。
5. 如需同步到 NotebookLM：将上层目录 `scripts/gas_notebooklm_sync.js` 贴入 Google Apps Script，填入你的 `DIGEST_URL` 与 Google Docs `DOC_ID`，设置每日触发器；`SEND_GMAIL_DIGEST` 默认为 `false`（仅静默写文档供 NotebookLM 读取）。
6. 如需拉取到本地供 AI 检索：使用上层目录 `scripts/Pull-CloudJournals.ps1` 通过 SSH/SCP 拉回月度 Markdown 归档。
