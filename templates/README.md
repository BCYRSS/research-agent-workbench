# 科研多格式模板库（`shared/templates/`）

> 所有跨会话复用的 **PPT / Word / LaTeX / Markdown / Draw.io** 模板按格式归档于对应子目录；配套 Python 脚本位于 [`../scripts/`](../scripts/README.md)。

## 目录结构与格式分区

| 目录 | 存放内容 | 说明 |
| --- | --- | --- |
| [`ppt/`](./ppt/README.md) | 组会文献汇报、多篇综述、期刊目录分享等 `.pptx` 母版 | 自行置入本校或课题组 16:9 母版，推荐配合 `../scripts/ppt_helper.py` 使用 |
| `word/` | 课程论文、开题报告、学位论文、期刊投稿 `.docx` 模板 | 配合 `docx-editor-cn` 与 `../scripts/clean_metadata.py` 使用 |
| `latex/` | 学位论文与期刊论文 `.tex` 模板包 | 按目标学校或期刊需求放入 `.cls`/`.bst` |
| [`markdown/`](./markdown/README.md) | 结构化研读报告、调研提纲等 `.md` 模板 | 已内置通用 [`文献研读报告_标准模板.md`](./markdown/%E6%96%87%E7%8C%AE%E7%A0%94%E8%AF%BB%E6%8A%A5%E5%91%8A_%E6%A0%87%E5%87%86%E6%A8%A1%E6%9D%BF.md) |
| [`drawio/`](./drawio/README.md) | 工艺流程图、机电/控制框图、技术路线 `.drawio` 底稿 | 可从官方仓库 `jgraph/drawio-diagrams` 按需引入工程底稿 |

## 使用规范
1. **禁止直接在原母版上改动**：先拷贝到当前会话 `outputs/` 再编辑，模板库保持干净占位符。
2. **PPT 去红波浪线与元数据清洗**：生成或修改 PPT 须调用 `../scripts/ppt_helper.py` 的 `finalize_and_save()` 写入 `noProof="1"`、原生页码并自动清洗隐藏文档属性，再用 PowerPoint COM 导图自检排版。
