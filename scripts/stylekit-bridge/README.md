# StyleKit Bridge · 全站通用一键换肤模块

无需后端代理、无 CORS 跨域限制，将 [StyleKit (`stylekit.top`)](https://www.stylekit.top/zh) 的 **151 套**视觉风格（含亮/暗双色 CSS 变量、圆角与阴影质感）打包为静态资源，供《期刊日报》以及未来任意自建网页开箱即用。

## 快速接入任意新网页（3 步）

1. 将 `stylekit-bridge.js` 与 `stylekit-themes.json` 复制到新网页静态目录。
2. 在新网页 `<head>` 或 CSS 中引用标准变量（兼容 shadcn 与 `--sk-*` 语义变量）：
   ```css
   :root {
     --sk-bg: #F8FAFC;
     --sk-card: #FFFFFF;
     --sk-fg: #0F172A;
     --sk-muted: #64748B;
     --sk-accent: #2563EB;
     --sk-border: #E2E8F0;
     --sk-radius: 10px;
     --sk-shadow: 0 8px 24px -8px rgba(0, 0, 0, .14);
   }
   body { background: var(--sk-bg); color: var(--sk-fg); }
   .card {
     background: var(--sk-card);
     border: 1px solid var(--sk-border);
     border-radius: var(--sk-radius);
     box-shadow: var(--sk-shadow);
   }
   ```
3. 在页面引入脚本并在设置区挂载内置皮肤选择器：
   ```html
   <div id="skinPicker"></div>
   <script src="stylekit-bridge.js"></script>
   <script>
     StyleKitBridge.restoreSaved();
     StyleKitBridge.mountPicker('#skinPicker', {
       onSelect: (slug) => console.log('Switched to:', slug)
     });
   </script>
   ```

## 更新 StyleKit 官方最新风格库
```bash
python sync_stylekit.py --out ./stylekit-themes.json
```
