# 通用科研脚本区（`shared/scripts/`）

放可跨课题复用的纯文本数据处理、格式转换或科研计算脚本（Python / MATLAB / PowerShell 等）。

- [`clean_metadata.py`](./clean_metadata.py)：Office（`.docx`/`.pptx`）、PDF（含 XMP）、图片（`.png`/`.jpg`）与 `.drawio` 隐藏元数据审计与自动清洗工具（消除开源库/`Agent`/假时间/异常编辑时长与旧批注痕迹）。
- [`ppt_helper.py`](./ppt_helper.py)：PPT 通用辅助模块（锁定字体、去红波浪线 `noProof="1"`、原生页码修复、三线表与保存自动清洗元数据）。
- [`build_toc_digest_ppt.py`](./build_toc_digest_ppt.py)：期刊目录分享 PPT 自动生成脚本（配合 3 页目录母版与同目录 `ppt_helper.py`）。
- [`zotero_push.py`](./zotero_push.py)：零依赖 Zotero Web API v3 自动建夹与批量推送工具（纯 Python 标准库，支持 `.ris`/JSON/DOI 解析、多级 `--parent "A/B"` 路径建夹与库内 DOI/标题自动去重关联，自动读取环境变量 `ZOTERO_API_KEY`）。
- [`cloud-journal-tracker/`](./cloud-journal-tracker/README.md)：零 LLM Token 24/7 纯 Python 顶刊追踪服务（含全覆盖分层双语翻译队列与静态 PWA 界面）。
- [`stylekit-bridge/`](./stylekit-bridge/README.md)：通用全站换肤桥接模块（151 套主题变量，零 CORS 依赖）。
- [`gas_notebooklm_sync.js`](./gas_notebooklm_sync.js) / [`Pull-CloudJournals.ps1`](./Pull-CloudJournals.ps1)：Google Apps Script 双语同步与本地归档拉取脚本。
- **勿放**未发表原始实验数据、超大文件（> 5 MB）或任何 API 密钥。
- `audit_sut_docx.py`：Word（`.docx`）全量格式审计脚本（`--mode course|proposal`），一次核验 `docDefaults zh-CN`、标题字号加粗与 run 级覆写、动态 2 字符缩进（`firstLineChars="200"`）、固定行距、图题/表题及参考文献格式（零异常退出码 `0`）。
- `qq_mail_fetch.py`：零依赖 QQ 邮箱 IMAP SSL 查信与文献传递 PDF 自动拉取脚本（从本机/用户环境变量读取 `QQ_MAIL_USER` 与 `QQ_MAIL_AUTH_CODE`，严禁落盘密码或授权码）。
