# PPT 模板选型与制片规范（`shared/templates/ppt/`）

> 将你自己课题组或学校的 16:9 标准母版放入本目录（默认命名为 `master_template.pptx`、`toc_template.pptx`，或通过环境变量 `PPT_MASTER_TEMPLATE` / `PPT_TOC_TEMPLATE` 指定），所有脚本生成均须经 `../../scripts/ppt_helper.py` 的 `finalize_and_save()` 去红线、原生页码修复与元数据清洗，并用 PowerPoint COM 导出 PNG 视觉检查。

## 通用学术制片原则
1. **幽灵大纲检验（Ghost Deck Test）**：制作前把全篇每页「结论型主标题」单独连读一遍，确保不看正文也能串起完整逻辑链。
2. **控字留白与视觉流**：每页聚焦 1 个主结论，精简条目短语（避免整段抄原文），优先「图左文右」，禁用无关装饰图标。
3. **就地修改保护**：对用户手工微调过的 `.pptx`，先镜像备份至 `_backup/` 再原地加载修改，严禁从空白母版重写覆盖。
