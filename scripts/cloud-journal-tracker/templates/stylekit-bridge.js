/* StyleKit Bridge v1.0 - Universal runtime theme switcher for static & web apps */
(function (global) {
  'use strict';

  const STORAGE_KEY = 'sk_bridge_theme_v1';
  const HSL_RE = /^\s*(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)%\s+(\d+(?:\.\d+)?)%\s*$/;
  const FEATURED_SLUGS = [
    'editorial', 'glassmorphism', 'neo-brutalist', 'macos-vibrancy',
    'natural-organic', 'modern-gradient', 'retro-vintage', 'minimalist-flat', 'soft-ui'
  ];

  const state = {
    catalog: null,
    bySlug: Object.create(null),
    loading: null,
    url: 'stylekit-themes.json',
    appliedProps: new Set(),
    activeSlug: '',
    activeTone: 'auto'
  };

  function parseHsl(raw) {
    const m = String(raw || '').match(HSL_RE);
    return m ? { h: Number(m[1]), s: Number(m[2]), l: Number(m[3]) } : null;
  }

  function toColor(raw, alpha) {
    const h = parseHsl(raw);
    if (h) {
      return alpha == null
        ? `hsl(${h.h} ${h.s}% ${h.l}%)`
        : `hsl(${h.h} ${h.s}% ${h.l}% / ${alpha})`;
    }
    if (!raw) return '';
    return alpha == null ? String(raw) : `color-mix(in srgb, ${raw} ${Math.round(alpha * 100)}%, transparent)`;
  }

  function pickAccent(vars, bgHsl, isDark, keys, fallbackHex) {
    const bgL = bgHsl ? bgHsl.l : (isDark ? 10 : 95);
    for (const k of keys) {
      const raw = vars[k];
      if (!raw) continue;
      const h = parseHsl(raw);
      if (!h || Math.abs(h.l - bgL) >= 18) return raw;
    }
    return fallbackHex;
  }

  function setRootVar(name, val) {
    if (!val && val !== 0) return;
    document.documentElement.style.setProperty(name, String(val));
    state.appliedProps.add(name);
  }

  function clearRootVars() {
    const root = document.documentElement;
    for (const k of state.appliedProps) {
      root.style.removeProperty(k);
    }
    state.appliedProps.clear();
    root.removeAttribute('data-stylekit');
    root.removeAttribute('data-stylekit-tone');
  }

  function resolveTone(tone) {
    if (tone === 'dark' || tone === 'light') return tone;
    return global.matchMedia && global.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }

  async function load(url) {
    if (url) state.url = url;
    if (state.catalog) return state.catalog;
    if (state.loading) return state.loading;
    state.loading = fetch(state.url, { cache: 'default' })
      .then(r => {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(data => {
        const list = Array.isArray(data && data.themes) ? data.themes : [];
        state.catalog = list;
        state.bySlug = Object.create(null);
        for (const t of list) state.bySlug[t.slug] = t;
        state.loading = null;
        return list;
      })
      .catch(err => {
        state.loading = null;
        throw err;
      });
    return state.loading;
  }

  function getSaved() {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null') || { slug: '', tone: 'auto' };
    } catch {
      return { slug: '', tone: 'auto' };
    }
  }

  function save(slug, tone) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ slug: slug || '', tone: tone || 'auto' }));
    } catch {}
  }

  function applyTheme(slug, tone) {
    const cleanSlug = (slug || '').trim();
    const useTone = tone || state.activeTone || 'auto';
    state.activeTone = useTone;

    if (!cleanSlug) {
      state.activeSlug = '';
      clearRootVars();
      return null;
    }

    const theme = state.bySlug[cleanSlug];
    if (!theme) return null;

    const effTone = resolveTone(useTone);
    const isDark = effTone === 'dark';
    const vars = (isDark ? theme.dark : theme.light) || theme.light || theme.dark || {};

    clearRootVars();
    const root = document.documentElement;
    root.dataset.stylekit = cleanSlug;
    root.dataset.stylekitTone = effTone;
    state.activeSlug = cleanSlug;

    // 1. Standard shadcn / Tailwind CSS variables
    for (const [k, v] of Object.entries(vars)) {
      if (typeof v === 'string' && v) setRootVar('--' + k, v);
    }

    // 2. Color-resolved universal --sk-* & Paper/App semantic variables
    const bgRaw = vars.background || (isDark ? '220 15% 10%' : '0 0% 98%');
    const fgRaw = vars.foreground || (isDark ? '0 0% 94%' : '0 0% 10%');
    const cardRaw = vars.card || bgRaw;
    const secRaw = vars.secondary || vars.muted || bgRaw;
    const mutFgRaw = vars['muted-foreground'] || fgRaw;
    const borderRaw = vars.border || mutFgRaw;
    const bgHsl = parseHsl(bgRaw);
    const bgIsDark = bgHsl ? bgHsl.l < 50 : isDark;

    const accentRaw = pickAccent(vars, bgHsl, bgIsDark, ['accent', 'primary', 'chart-2', 'chart-1'], bgIsDark ? '#E2573C' : '#C23B22');
    const ochreRaw = pickAccent(vars, bgHsl, bgIsDark, ['chart-5', 'chart-4', 'accent', 'primary'], bgIsDark ? '#D9A441' : '#A8761A');
    const greenRaw = pickAccent(vars, bgHsl, bgIsDark, ['chart-3', 'chart-4', 'primary'], bgIsDark ? '#34D399' : '#0F6B3E');

    const bgCol = toColor(bgRaw);
    const cardCol = toColor(cardRaw);
    const secCol = toColor(secRaw);
    const fgCol = toColor(fgRaw);
    const fg2Col = toColor(fgRaw, 0.84);
    const mutedCol = toColor(mutFgRaw, parseHsl(mutFgRaw) ? null : 0.72);
    const borderCol = toColor(borderRaw, 0.78);
    const accentCol = toColor(accentRaw);
    const ochreCol = toColor(ochreRaw);
    const greenCol = toColor(greenRaw);
    const radiusVal = vars.radius || (cleanSlug.includes('brutal') ? '0px' : '10px');

    const isBrutal = radiusVal === '0rem' || radiusVal === '0px' || cleanSlug.includes('brutal');
    const isGlass = cleanSlug.includes('glass') || cleanSlug.includes('vibrancy') || cleanSlug.includes('liquid');
    const glassBg = toColor(cardRaw, isBrutal ? 0.96 : (isGlass ? (bgIsDark ? 0.52 : 0.62) : (bgIsDark ? 0.76 : 0.78)));
    const glassHover = toColor(cardRaw, isBrutal ? 1 : 0.92);
    const shadowVal = isBrutal
      ? `3px 3px 0 ${borderCol}`
      : (bgIsDark ? '0 14px 32px -12px rgba(0,0,0,0.68)' : '0 10px 28px -12px rgba(15,23,42,0.18)');
    const glassShadow = isBrutal
      ? `2px 2px 0 ${borderCol}`
      : (bgIsDark ? '0 8px 22px -6px rgba(0,0,0,0.58), inset 0 1px 0 rgba(255,255,255,0.16)' : '0 6px 18px -4px rgba(15,23,42,0.14), inset 0 1px 0 rgba(255,255,255,0.82)');

    // Universal --sk-* contract
    setRootVar('--sk-bg', bgCol);
    setRootVar('--sk-bg-2', secCol);
    setRootVar('--sk-card', cardCol);
    setRootVar('--sk-fg', fgCol);
    setRootVar('--sk-fg-2', fg2Col);
    setRootVar('--sk-muted', mutedCol);
    setRootVar('--sk-primary', toColor(vars.primary || accentRaw));
    setRootVar('--sk-accent', accentCol);
    setRootVar('--sk-border', borderCol);
    setRootVar('--sk-radius', radiusVal);
    setRootVar('--sk-glass', glassBg);
    setRootVar('--sk-glass-edge', borderCol);
    setRootVar('--sk-shadow', shadowVal);

    // Direct mapping for 期刊日报 / PaperRadar CSS vars
    setRootVar('--paper', bgCol);
    setRootVar('--paper-2', secCol);
    setRootVar('--paper-3', borderCol);
    setRootVar('--plate', cardCol);
    setRootVar('--ink', fgCol);
    setRootVar('--ink-2', fg2Col);
    setRootVar('--muted', mutedCol);
    setRootVar('--rule', borderCol);
    setRootVar('--red', accentCol);
    setRootVar('--red-soft', toColor(accentRaw, 0.13));
    setRootVar('--ochre', ochreCol);
    setRootVar('--ochre-soft', toColor(ochreRaw, 0.14));
    setRootVar('--green', greenCol);
    setRootVar('--green-soft', toColor(greenRaw, 0.13));
    setRootVar('--glass', glassBg);
    setRootVar('--glass-hover', glassHover);
    setRootVar('--glass-edge', borderCol);
    setRootVar('--glass-hi', bgIsDark ? 'rgba(255,255,255,0.16)' : 'rgba(255,255,255,0.88)');
    setRootVar('--glass-shadow', glassShadow);
    setRootVar('--shadow', shadowVal);

    return theme;
  }

  function injectPickerCss() {
    if (document.getElementById('sk-picker-css')) return;
    const st = document.createElement('style');
    st.id = 'sk-picker-css';
    st.textContent = `
      .sk-wrap{display:flex;flex-direction:column;gap:8px}
      .sk-row{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
      .sk-search{flex:1;min-width:160px;padding:7px 10px;border:1px solid var(--sk-border,var(--rule,#ccc));border-radius:8px;background:var(--sk-card,var(--plate,#fff));color:var(--sk-fg,var(--ink,#111));font-size:13px}
      .sk-tone{display:inline-flex;border:1px solid var(--sk-border,var(--rule,#ccc));border-radius:8px;overflow:hidden}
      .sk-tone button{padding:6px 10px;font-size:12px;color:var(--sk-muted,var(--muted,#666));background:var(--sk-bg-2,var(--paper-2,#eee))}
      .sk-tone button+button{border-left:1px solid var(--sk-border,var(--rule,#ccc))}
      .sk-tone button.on{background:var(--sk-fg,var(--ink,#111));color:var(--sk-bg,var(--paper,#fff));font-weight:700}
      .sk-chips{display:flex;flex-wrap:wrap;gap:6px}
      .sk-chip{padding:4px 10px;border-radius:999px;font-size:12px;border:1px solid var(--sk-border,var(--rule,#ccc));background:var(--sk-bg-2,var(--paper-2,#eee));color:var(--sk-fg,var(--ink,#111));cursor:pointer}
      .sk-chip.on{background:var(--sk-accent,var(--red,#C23B22));color:#fff;border-color:transparent;font-weight:700}
      .sk-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(148px,1fr));gap:7px;max-height:320px;overflow-y:auto;padding:2px}
      .sk-item{text-align:left;padding:8px 9px;border-radius:9px;border:1px solid var(--sk-border,var(--rule,#ccc));background:var(--sk-card,var(--plate,#fff));color:var(--sk-fg,var(--ink,#111));display:flex;flex-direction:column;gap:4px;cursor:pointer}
      .sk-item.on{border-color:var(--sk-accent,var(--red,#C23B22));box-shadow:0 0 0 1.5px var(--sk-accent,var(--red,#C23B22))}
      .sk-item-top{display:flex;align-items:center;justify-content:space-between;gap:6px}
      .sk-item-name{font-size:12.5px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .sk-item-en{font-size:10.5px;color:var(--sk-muted,var(--muted,#666));white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .sk-dots{display:inline-flex;gap:3px;flex:none}
      .sk-dot{width:10px;height:10px;border-radius:50%;border:1px solid rgba(128,128,128,.35)}
    `;
    document.head.appendChild(st);
  }

  async function mountPicker(target, opts) {
    const el = typeof target === 'string' ? document.querySelector(target) : target;
    if (!el) return;
    const o = opts || {};
    injectPickerCss();
    el.innerHTML = '<div style="font-size:12.5px;color:var(--muted,#888)">正在加载 StyleKit 风格库…</div>';

    let themes = [];
    try {
      themes = await load(o.themesUrl);
    } catch (e) {
      el.innerHTML = `<div style="font-size:12.5px;color:var(--red,#c23)">StyleKit 风格库加载失败（${e.message}）</div>`;
      return;
    }

    const getCur = () => ({ slug: o.getSlug ? o.getSlug() : state.activeSlug, tone: o.getTone ? o.getTone() : state.activeTone });
    const choose = (slug, tone) => {
      const nextSlug = slug !== undefined ? slug : getCur().slug;
      const nextTone = tone !== undefined ? tone : getCur().tone;
      applyTheme(nextSlug, nextTone);
      if (o.autoSave !== false) save(nextSlug, nextTone);
      if (typeof o.onChange === 'function') o.onChange(nextSlug, nextTone, state.bySlug[nextSlug] || null);
      render();
    };

    let q = '';
    const escH = s => String(s || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

    function render() {
      const { slug: curSlug, tone: curTone } = getCur();
      const effDark = resolveTone(curTone) === 'dark';
      const featured = FEATURED_SLUGS.map(s => state.bySlug[s]).filter(Boolean);
      const ql = q.trim().toLowerCase();
      const filtered = themes.filter(t => !ql || `${t.name} ${t.nameEn} ${t.slug} ${t.desc}`.toLowerCase().includes(ql));
      const shown = filtered;

      el.innerHTML = `
        <div class="sk-wrap">
          <div class="sk-row">
            <input type="search" class="sk-search" placeholder="搜索全部 ${themes.length} 套风格（如：杂志 / 玻璃 / 野兽 / 极简 / 复古）..." value="${escH(q)}">
            <div class="sk-tone">
              <button data-tone="auto" class="${curTone === 'auto' ? 'on' : ''}">自动</button>
              <button data-tone="light" class="${curTone === 'light' ? 'on' : ''}">浅色</button>
              <button data-tone="dark" class="${curTone === 'dark' ? 'on' : ''}">暗色</button>
            </div>
          </div>
          <div class="sk-chips">
            <button class="sk-chip ${!curSlug ? 'on' : ''}" data-slug="">恢复默认</button>
            <button class="sk-chip" data-random="1">随机换一套</button>
            ${featured.map(t => `<button class="sk-chip ${curSlug === t.slug ? 'on' : ''}" data-slug="${escH(t.slug)}">${escH(t.name)}</button>`).join('')}
          </div>
          <div class="sk-grid">
            ${shown.map(t => {
              const tv = (effDark ? t.dark : t.light) || t.light || {};
              const d1 = toColor(tv.background || '0 0% 100%');
              const d2 = toColor(tv.card || tv.background || '0 0% 95%');
              const d3 = toColor(tv.accent || tv.primary || '0 0% 20%');
              return `<button class="sk-item ${curSlug === t.slug ? 'on' : ''}" data-slug="${escH(t.slug)}" title="${escH(t.desc)}">
                <div class="sk-item-top">
                  <span class="sk-item-name">${escH(t.name)}</span>
                  <span class="sk-dots"><i class="sk-dot" style="background:${d1}"></i><i class="sk-dot" style="background:${d2}"></i><i class="sk-dot" style="background:${d3}"></i></span>
                </div>
                <span class="sk-item-en">${escH(t.nameEn)}</span>
              </button>`;
            }).join('')}
          </div>
          <div style="font-size:11px;color:var(--sk-muted,var(--muted,#888))">
            当前：${curSlug && state.bySlug[curSlug] ? `${escH(state.bySlug[curSlug].name)} (${escH(curSlug)})` : '网页原生默认主题'} ｜ 列表中显示 ${shown.length} / ${themes.length} 套风格（上下滑动可浏览全部）
          </div>
        </div>`;

      const inp = el.querySelector('.sk-search');
      inp.addEventListener('input', e => {
        q = e.target.value;
        const pos = inp.selectionStart;
        render();
        const ni = el.querySelector('.sk-search');
        if (ni) { ni.focus(); ni.setSelectionRange(pos, pos); }
      });
      const rndBtn = el.querySelector('[data-random]');
      if (rndBtn) rndBtn.addEventListener('click', () => {
        if (!themes.length) return;
        const pick = themes[Math.floor(Math.random() * themes.length)];
        choose(pick.slug, undefined);
      });
      el.querySelectorAll('.sk-tone button').forEach(b => b.addEventListener('click', () => choose(undefined, b.dataset.tone)));
      el.querySelectorAll('[data-slug]').forEach(b => b.addEventListener('click', () => choose(b.dataset.slug, undefined)));
    }
    render();
  }

  async function restoreSaved(opts) {
    const o = opts || {};
    const saved = getSaved();
    if (!saved.slug) return null;
    await load(o.themesUrl);
    return applyTheme(saved.slug, saved.tone);
  }

  global.StyleKitBridge = {
    load,
    applyTheme,
    clear: () => applyTheme(''),
    getSaved,
    save,
    restoreSaved,
    mountPicker,
    getTheme: slug => state.bySlug[slug] || null,
    getCatalog: () => state.catalog || []
  };
})(window);
