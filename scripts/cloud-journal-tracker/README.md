# 24/7 云端顶刊与 arXiv 追踪雷达（PaperScroll 双模交互 + 可切换免费中文翻译）

在低配云端 Linux ECS（如 2 核 2G 内存）上以极低资源开销运行的科研追踪系统，融合了：

- **多源内容抓取**：
  - 传统同行评审期刊：RSS（优先）+ Crossref Polite Pool + OpenAlex / Europe PMC 摘要补全；
  - `arXiv` 前沿预印本（支持多分类批量拉取与关键词打分过滤，如 `cs.RO`、`eess.SY`、`cs.CV`、`cs.LG`、`physics.app-ph`、`physics.ins-det`）。
- **PaperScroll 规则拆句（`glance.py`，适配自 MIT 协议 [`yanggoumao2/paperscroll`](https://github.com/yanggoumao2/paperscroll)）**：零大模型、零内存向量库，直接抽出 **Problem / Method / Result** 原文三句话、代码链接与环境/硬件指标。
- **可切换免费中文翻译 + SQLite 永久缓存**：优先使用智谱开放平台免费 Flash 系列（环境变量 `ZHIPU_API_KEY` / `ZHIPU_MODEL`，默认 `glm-4.7-flash` 自动兜底 `glm-4-flash`），无 Key 或超限自动降级到 `MyMemory` 免费接口；每句话仅翻一次并永久缓存于 `archive.db`。
- **双模静态网页（`templates/index.html`）**：支持 **列表模式 / PaperScroll 刷卡双栏模式（↑↓ 翻篇）**、中英切换、三档密度、纸张/夜间主题与 PWA 添加到手机桌面。
- **防泄密要求**：
  - 严禁在服务端定时脚本中写入个人交互套餐 Key；
  - 所有 Key、邮箱与路径 Token 统一置于 `/etc/journal-tracker.env`（权限 `600`）。

## 部署步骤

1. 复制 `config.example.json` 为 `config.json`，按你的研究方向替换 `journals`（期刊 ISSN）、`arxiv.categories`、`news_feeds` 与 `keywords` 评分权重。
2. 在云主机创建 `/etc/journal-tracker.env`：
   ```bash
   JOURNAL_HUB_ROOT=/var/www/journal-hub
   JOURNAL_HUB_TOKEN=替换为32位以上随机字符
   CROSSREF_MAILTO=your_email@example.com
   ZHIPU_API_KEY=可选_智谱开放平台免费FlashKey
   ZHIPU_MODEL=glm-4.7-flash
   ```
3. 手动试跑一次生成静态页：`python3 tracker.py`
4. 配置 `systemd` service + timer 定时更新，并在 Nginx 暴露 `/hub-<TOKEN>/` 静态目录（带 `X-Robots-Tag: noindex, nofollow`）。
5. 如需同步到 NotebookLM：将上层目录 `scripts/gas_notebooklm_sync.js` 贴入 Google Apps Script（`SEND_GMAIL_DIGEST` 默认为 `false`）。
6. 如需拉取到本地供 AI 检索：使用上层目录 `scripts/Pull-CloudJournals.ps1`。
