---
name: drawio-diagram
description: 使用本地 Draw.io Desktop 生成与导出可编辑的科研流程图、设备原理图、传感/控制系统框图、技术路线图与系统架构图；自动执行 --normalize 校验修复、导出高清 PNG + 矢量裁剪 PDF/SVG（内嵌可编辑源 XML），并用视觉读取导出 PNG 自检排版。
---

# Draw.io 本地绘图与无头导出工作流

## 工具分工边界
- **统计数据图**（折线、柱状、散点、误差棒、出版规范微调）→ 用 **`tavotto-figure`**。
- **科研框图 / 设备与系统图**（设备结构/工艺流程图、机电传感与控制框图、技术路线图、软件/实验架构图，要求文字清晰、矢量可编辑）→ 用本 Skill（**`drawio-diagram`**）。
- **写实概念插画 / 艺术封面** → 用 `image-generator`。

## 本地路径配置
- Draw.io 客户端：通过环境变量 `DRAWIO_EXE` 指定 `draw.io.exe`（或使用系统默认安装路径 / PATH 自动探测）。
- 助手脚本：`<TOOLS_DIR>\drawio-helper\drawio_helper.py`。

## 执行步骤

1. **编写原生 `.drawio` XML（优先）或 `.mmd` Mermaid 源文件**：
   - 将源文件保存到当前会话 `outputs/`（或指定的项目/论文目录）。
   - 生成 `.drawio` XML 排版规范：
     - 中文/英文混合标签需预留充足节点宽高（建议单行中文节点 `width >= 150`、`height >= 50`，多行说明设 `whiteSpace=wrap;html=1`）；
     - 统一使用 `edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;` 正交连线并明确 `source`/`target` 或显式路由点，避免斜穿节点；
     - 配色保持科研克制浅色系（如浅蓝 `#dae8fc`/`#6c8ebf`、浅绿 `#d5e8d4`/`#82b366`、浅橙 `#ffe6cc`/`#d79b00`、灰框 `#f5f5f5`/`#666666`），方便直接嵌入论文与 PPT。

2. **调用助手脚本无头导出高清成品**：
   ```powershell
   python "<TOOLS_DIR>\drawio-helper\drawio_helper.py" export "<diagram.drawio>" --formats png,pdf
   ```
   - 默认参数说明：
     - `--normalize`（默认开启）：导出前自动修复生成图中的连线归属、缺省几何体与容器裁剪；
     - `-e`（默认开启）：将可编辑 `.drawio` 源码内嵌进导出的 `png`/`pdf`/`svg` 中，以后拖进 Draw.io 仍可直接二次编辑；
     - `--scale 3 --border 12 --theme light`：默认导出 3 倍高清白底 PNG（适合直接插 PPT/Word）与 `--crop` 矢量裁边 PDF（适合论文排版）；
     - 需要自动排版时可追加 `--layout horizontalFlow` / `verticalFlow` / `elkLayered`；需要矢量网页/二次编辑可加上 `--formats png,pdf,svg`。

3. **必须视觉自检导出图（强制）**：
   - 导出成功后，立刻用 `read_file` 读取生成的 `.png` 文件逐眼核查：
     - 文字是否被裁剪、溢出方框或与连线重叠；
     - 箭头方向、节点对齐、分组框边距是否工整美观；
     - 发现任何视觉瑕疵必须修改 `.drawio` 源码并重新导出验证后再交付。

4. **按需在桌面端打开微调**：
   ```powershell
   python "<TOOLS_DIR>\drawio-helper\drawio_helper.py" open "<diagram.drawio>"
   ```
