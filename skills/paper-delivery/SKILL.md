---
name: paper-delivery
description: >-
  <你的学校>校外环境下的文献全文 PDF 分级获取与打包流程。在用户按期刊/清单编号请求下载文献、提及百链文献传递或 QQ 邮箱收文献附件时使用。
---

# 校外全文 PDF 分级获取与打包（`paper-delivery`）

## 1. 编号歧义先核对
- 若用户按序号请求下载（如某期期刊分享的“第 5、10、56 篇”），先检查是否存在**重点精读 / 其他文献 / 官网总目录**多套编号重叠；若有重叠，先列出中英文题名与 DOI 对照表向用户确认，再执行下载或删改。

## 2. 三级无绕过获取链（严禁破解或跳过验证码 / Turnstile）
1. **开放获取（OA）优先走无 WAF 镜像**（避开 `pubs.acs.org`、`europepmc.org` 的 Cloudflare 验证与 PMC 网页质询）：
   - 先查 OpenAlex `locations` 中的高校/机构知识库直链（如 `repositori.*`）；
   - 若文章有 `PMCID`，优先探测官方 **PMC Open Data AWS S3**：`https://pmc-oa-opendata.s3.amazonaws.com/{PMCID}.1/{PMCID}.1.pdf`。
2. **闭源订阅文献不盲撞 WoS / 出版商外链**：
   - <高校>远程平台（`<SCHOOL_REMOTE_LIBRARY_URL>`）未订购 ACS 等外文全文库，Web of Science `Full Text at Publisher` 跳外链会报 `500 请求非法`；闭源篇目直接走**百链外文搜索 → 图书馆文献传递**。
   - 传递表单含 4 位图形验证码时，在 `ego-browser` 停在对应检索/传递页并调用 `await task.handOff()`，交由用户填邮箱（默认 `QQ_MAIL_USER`）与验证码提交。
3. **QQ 邮箱自动拉取与完整性检验**：
   - 用户确认邮件到达后，运行 `python <WORKSPACE_DIR>\shared\scripts\qq_mail_fetch.py --fetch --days 7 --out <papers目录>`（默认同时扫描 `INBOX` 与 `Junk`，自动识别百链 `回复：<英文题名>` 附件及下载链接），并用 `pymupdf` 逐份核对总页数与首页正文无误。

## 3. 归档与打包规范
- 单篇原文同步留存于会话 `outputs/.../papers/` 与 `shared/finals/<专题>/papers/`（原始出版商 PDF 保持原样，不跑破坏性清洗；自制汇报/文档仍按规范审计）。
- 若用户要求打压缩包交付，包内 PDF 使用**各自原英文题名**命名（仅将 `: < > " / \ | ? *` 替换为 `_`），并用 `zipfile.ZipFile.testzip()` 校验归档完整性。
