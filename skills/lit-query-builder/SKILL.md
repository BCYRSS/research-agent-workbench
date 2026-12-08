---
name: lit-query-builder
description: 科研文献语义提词与多库检索式精炼助手。结合 paper-lookup 挖出的真实英文术语，按 Web of Science、Scopus、ScienceDirect、CNKI 知网、万方各自语法硬约束，输出去重后的规范布尔检索式与知网/万方一键直达检索链接。触发词：检索式、构造检索式、去WoS搜、去知网搜、去万方搜、去ScienceDirect搜、Scopus检索。
---

# 多库语义提词与检索式构建（`lit-query-builder`）

定位：**先广搜定术语 → 再按各数据库硬规则拼出可直接复制或一键点击的检索式**，不替代 `paper-lookup` 查真 DOI，也不在无授权时硬爬付费库。

---

## 工作流程（3 步出式）

### 1. 拆解核心概念与语义扩展
- **剥离虚词与过细修饰**：从课题中抽 `2～3` 个核心概念组（例：`微塑料检测 + 微波/微流控传感`、`工业废水 + 关键矿物回收`）；剔除“研究/基于/效果/优化”等非实体动作词，初次检索**查全优先**。
- **英文术语锚定（优先接力 `paper-lookup`）**：先用 `paper-lookup` 查 3～5 篇相关真论文，从标题/摘要中提取**权威英文表达 + 常见缩写 + 英美拼写**（非医学主题不强套 MeSH）。
- **中文术语扩展**：补全全称/简称、常见译名差异、上位通称及中文文献里高频出现的英文缩写。

### 2. 去重与词组清洗
- **包含去重**：短词检索已完全覆盖长词时删去长词（如保留 `微塑料` 删 `水中微塑料`，英文保留 `microplastic*` 删衍生短语）；
- **短语加引号**：多词英文短语必须用 `"..."` 包裹；
- **数量克制**：常规每组保留 `3～6` 个最高信息量词汇（ScienceDirect 须再按总预算收紧）。

### 3. 按目标库硬规则生成检索式与直达链接

| 数据库 | 截词符 `*`/`?` | 逻辑符与特殊限制 | 交付形式 |
| :--- | :--- | :--- | :--- |
| **Web of Science** | 支持 `*`（带 `*` 短语整体加引号） | 每组一层括号，最外层不套多余括号 | 换行版 + 单行版 |
| **Scopus** | 支持 `*`、`?` | `AND`/`OR` **数量无上限**（综述查全首选） | `TITLE-ABS-KEY` 适用式 |
| **ScienceDirect** | **严禁 `*`** | `AND` + `OR` 总数 **必须 `<= 8`** | 精简至总词数 `<= 9` |
| **CNKI 知网** | **不支持 `*`** | `*` = AND、`+` = OR、`-` = NOT；总字数 **`<= 99`** | 检索式 + Python 拼接直达 URL |
| **万方** | **不支持 `*`** | 标准 `AND` / `OR`；可用 `主题:(检索式)` 编码 | 检索式 + Python 拼接直达 URL |

#### 知网 / 万方一键直达链接生成命令（务必用 Python URL 编码，勿手拼 `%`）
```powershell
# 知网（总库默认参数，kw= 后接 URL 编码，安全保留 *）
python -c "from urllib.parse import quote; q='(微塑料+微塑料颗粒)*(微波+微流控)'; print('https://kns.cnki.net/kns8s/defaultresult/index?crossids=YSTT4HG0%2CLSTPFY1C%2CEMRPGLPA%2CJUP3MUPD%2CMPMFIG1A%2CWQ0UVIAA%2CBLZOG7CK%2CPWFIRAGL%2CNLBO1Z6R%2CNN3FJMUV&korder=SU&kw=' + quote(q, safe='*'))"

# 万方（主题检索）
python -c "from urllib.parse import quote; q='(微塑料 OR 微塑料颗粒) AND (微波 OR 微流控)'; print('https://s.wanfangdata.com.cn/paper?q=' + quote(f'主题:({q})', safe='()'))"
```
- 交付前检查：CNKI 检索式长度 `<= 99` 字符；生成链接不得包含未编码中文、空格或换行；仅以 `[点击直达检索结果](URL)` 形式交付。
- **PowerShell 5.1 注意**：运行含中文或嵌套引号的复杂脚本时，改用 `@' ... '@ | python -` 或独立 `.py` 文件，避免 `python -c` 引号拆裂或乱码。

---

## 检索后接力提醒
- **批量摸底与自动入库（推荐）**：直接衔接 `lit-sweep-zotero`，通过 `ego-browser` 在已登录校内 WoS/知网导出 `.ris`，合并 OpenAlex 引文滚雪球后由 `shared/scripts/zotero_push.py` 自动建夹去重推入 Zotero；**单篇随手收藏**可用 Zotero Connector（建议配合 `ZotMoov` 自动外移纯 PDF 至 `<ZOTERO_PDF_DIR>`）。筛选定稿后进入 `lit-study-self` 或 `lit-report-ppt`。
