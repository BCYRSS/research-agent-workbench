# 环境部署指南（Bootstrap）

在新电脑快速恢复本套通用科研 AI 工作台的完整步骤。所有路径与账户均通过变量解耦，按需替换为你自己的目录即可。

---

## 一、推荐本地目录规划

| 逻辑角色 | 推荐路径示例 | 用途 |
|---|---|---|
| `<WORKSPACE_DIR>` | `D:\ResearchWorkspace` | 主 Agent 工作区（含 `AGENTS.md`、`sessions/`、`shared/`） |
| `<DSH_WORK_DIR>` | `D:\DSH_Workspace` | DeepSeek 交叉审稿独立工作区（与主区隔离，防止递归调用） |
| `<TOOLS_DIR>` | `D:\AGYTools` | 本地封装工具（`dsh-review`、`drawio-helper`、`qoder-review`） |
| `<LIB_ROOT>` | `D:\ResearchLibrary` | 个人文献库根目录 |
| `<ZOTERO_PDF_DIR>` | `<LIB_ROOT>\Zotero_PDFs` | Zotero + ZotMoov 集中纯 PDF 附件目录 |
| `<OBSIDIAN_VAULT>` | `<LIB_ROOT>\Notes` | Obsidian 笔记库（内建 `研读报告\` 子目录） |

---

## 二、文件与技能恢复映射表

| 仓库来源 | 本机目标位置 | 说明 |
|---|---|---|
| `rules/atv/AGENTS.md` | `<WORKSPACE_DIR>\AGENTS.md` | 替换 `<研究方向>`、`<目录路径>` 与 Obsidian 同步目标 |
| `rules/dsh/AGENTS.md` | `<DSH_WORK_DIR>\AGENTS.md` | DSH 只读交叉审稿专用规则 |
| `templates/ppt_helper.py` | `<WORKSPACE_DIR>\shared\templates\ppt_helper.py` | PPT 去红线与排版辅助库 |
| `templates/文献研读报告_标准模板.md` | `<WORKSPACE_DIR>\shared\templates\文献研读报告_标准模板.md` | 统一文献精读 Markdown 模板 |
| `skills/*` | `%USERPROFILE%\.gemini\config\skills\`（或 `.agents\skills\`） | 按需拷贝技能目录，并将技能内 `<...>` 替换为真实工具路径 |
| `tools/dsh-review/` | `<TOOLS_DIR>\dsh-review\` | 设置环境变量 `DSH_WORK_DIR=<DSH_WORK_DIR>` |
| `tools/drawio-helper/` | `<TOOLS_DIR>\drawio-helper\` | 设置环境变量 `DRAWIO_EXE=...\draw.io.exe` |
| `tools/qoder-review/` | `<TOOLS_DIR>\qoder-review\` | 设置环境变量 `QODER_SSH_HOST=<你的SSH别名>`、`TOOLS_DIR=<TOOLS_DIR>` |
| `tools/AntigravityProxy/` | 任意工具目录 | 按脚本内说明配置本地代理端口 |

---

## 三、关键第三方组件与防冲突配置

### 1. 按需单技能安装 `paper-lookup`（避免 Token 膨胀）

使用 Git 稀疏检出只安装 [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills) 的 `skills/paper-lookup`：

```powershell
git clone --depth 1 --filter=blob:none --sparse https://github.com/K-Dense-AI/scientific-agent-skills.git "$env:TEMP\scientific-skills"
git -C "$env:TEMP\scientific-skills" sparse-checkout set skills/paper-lookup
Copy-Item -Recurse -Force "$env:TEMP\scientific-skills\skills\paper-lookup" "$env:USERPROFILE\.agents\skills\paper-lookup"
pip install requests
```

建议前往 OpenAlex 官网申请免费 API Key，并在 Windows 用户环境变量中添加：
- `OPENALEX_API_KEY=<你的Key>`

### 2. Zotero + ZotMoov + Obsidian + 网盘零冲突联动

1. **Zotero 附件外挂（Plan A）**：安装 `ZotMoov`，将目标目录设为 `<ZOTERO_PDF_DIR>`（开启自动移动纯 PDF 为链接附件）；在 Zotero 高级设置 → 文件和文件夹中将「链接附件根目录（`baseAttachmentPath`）」设为 `<LIB_ROOT>`。
2. **Obsidian 防同步冲突**：若同时使用第三方仓库同步插件（如 `sync-vault-ce`）和桌面网盘（如 Google Drive / OneDrive），在同步插件 `ignorePattern` 中屏蔽隐藏缓存与网盘冲突文件：
   ```regex
   (^|/)\.(obsidian|trash|git)/|conflicted|\(\d+\)\.
   ```
3. **Google Drive + NotebookLM**：将 `<ZOTERO_PDF_DIR>`、`<OBSIDIAN_VAULT>\研读报告` 和 `<WORKSPACE_DIR>\shared` 镜像同步至 Google Drive，即可在 NotebookLM 中一键挂载精选 PDF 与每日双语顶刊简报 Google Doc。

### 3. （可选）24/7 云端顶刊追踪雷达

参考 [`scripts/cloud-journal-tracker/README.md`](scripts/cloud-journal-tracker/README.md) 部署到个人云主机，配合 [`scripts/gas_notebooklm_sync.js`](scripts/gas_notebooklm_sync.js) 与 [`scripts/Pull-CloudJournals.ps1`](scripts/Pull-CloudJournals.ps1) 使用。
