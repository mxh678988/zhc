/* ============================================================
   ZHC Studio 2.0 · 前端核心
   命名空间 window.Z：状态、后端桥、高亮、编辑器、文件、命令
   ============================================================ */
(function () {
  'use strict';

  const Z = (window.Z = window.Z || {});
  const L = window.ZHC_LANG || { keywords: [], types: [], builtins: [], errors: [] };

  /* ---------------- 工具 ---------------- */
  const $ = (id) => document.getElementById(id);
  const html = (s) =>
    String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  Z.$ = $;
  Z.html = html;

  const ICONS = {
    ok: 'i-check', err: 'i-warn', warn: 'i-warn', info: 'i-info', file: 'i-files', folder: 'i-folder'
  };
  Z.ICONS = ICONS;

  Z.toast = function (msg, kind) {
    kind = kind || 'info';
    const box = $('toasts');
    if (!box) return;
    const el = document.createElement('div');
    el.className = 'toast ' + kind;
    el.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><use href="#${ICONS[kind] || 'i-info'}"/></svg><span>${html(msg)}</span>`;
    box.appendChild(el);
    setTimeout(() => {
      el.classList.add('out');
      setTimeout(() => el.remove(), 200);
    }, kind === 'err' ? 5200 : 3000);
  };

  /* ---------------- 后端桥 ---------------- */
  function pickInvoke() {
    const T = window.__TAURI__;
    if (T && T.core && typeof T.core.invoke === 'function') return T.core.invoke.bind(T.core);
    if (T && T.tauri && typeof T.tauri.invoke === 'function') return T.tauri.invoke.bind(T.tauri);
    return null;
  }
  const INVOKE = pickInvoke();
  Z.hasBackend = !!INVOKE;

  function fmtErr(e) {
    if (e == null) return '未知错误';
    if (typeof e === 'string') return e;
    if (e.message) return e.message;
    try { return JSON.stringify(e); } catch (_) { return String(e); }
  }
  Z.fmtErr = fmtErr;

  Z.call = async function (cmd, args) {
    if (!INVOKE) throw new Error('未检测到 Tauri 后端（请在 ZHC Studio 桌面壳内运行）');
    try {
      return await INVOKE(cmd, args || {});
    } catch (e) {
      throw new Error(fmtErr(e));
    }
  };

  /* ---------------- 语言面数据 ---------------- */
  const KW = new Set(L.keywords || []);
  const TY = new Set(L.types || []);
  const BUILTINS = new Map();
  (L.builtins || []).forEach((b) => BUILTINS.set(b.name, b));
  const FN = new Set(BUILTINS.keys());

  const ERRORS = new Map();
  (L.errors || []).forEach((e) => {
    // 错误码表里模板被反引号包裹，这里剥壳
    let tpl = String(e.name || '').replace(/`/g, '');
    ERRORS.set(e.code, { code: e.code, tpl: tpl, text: tpl.replace(/^\[[^\]]+\]\s*/, '') });
  });

  const KW_SORTED = Array.from(KW).sort((a, b) => b.length - a.length);
  const FN_SORTED = Array.from(FN).sort((a, b) => b.length - a.length);
  const TY_SORTED = Array.from(TY).sort((a, b) => b.length - a.length);

  Z.lang = { KW, TY, FN, BUILTINS, ERRORS, keywords: L.keywords || [], errors: L.errors || [], builtins: L.builtins || [] };

  const isWordChar = (c) => /[\u4e00-\u9fa5A-Za-z0-9_]/.test(c);

  /* ---------------- 高亮 ---------------- */
  function tokenizeLine(line) {
    let out = '';
    let i = 0;
    const n = line.length;
    while (i < n) {
      const c = line[i];

      // 行注释：# 与 //
      if (c === '#' || (c === '/' && line[i + 1] === '/')) {
        out += '<span class="c">' + html(line.slice(i)) + '</span>';
        break;
      }
      // 字符串
      if (c === '"' || c === '“' || c === '「') {
        const close = c === '"' ? '"' : c === '“' ? '”' : '」';
        let j = i + 1;
        while (j < n) {
          if (line[j] === '\\') { j += 2; continue; }
          if (line[j] === close) { j++; break; }
          j++;
        }
        out += '<span class="s">' + html(line.slice(i, Math.min(j, n))) + '</span>';
        i = Math.min(j, n);
        continue;
      }
      // 数字
      if (/[0-9]/.test(c)) {
        let j = i;
        while (j < n && /[0-9._]/.test(line[j])) j++;
        out += '<span class="n">' + html(line.slice(i, j)) + '</span>';
        i = j;
        continue;
      }
      // 标识符 / 关键字 / 类型 / 内置函数
      if (isWordChar(c)) {
        let hit = null;
        for (const kw of KW_SORTED) {
          if (line.startsWith(kw, i)) {
            const nx = line[i + kw.length];
            if (nx === undefined || !isWordChar(nx)) { hit = { w: kw, cls: 'k' }; break; }
          }
        }
        if (!hit) {
          for (const ty of TY_SORTED) {
            if (line.startsWith(ty, i)) {
              const nx = line[i + ty.length];
              if (nx === undefined || !isWordChar(nx)) { hit = { w: ty, cls: 't' }; break; }
            }
          }
        }
        if (!hit) {
          for (const fn of FN_SORTED) {
            if (line.startsWith(fn, i)) {
              const nx = line[i + fn.length];
              if (nx === '(' || nx === '（') { hit = { w: fn, cls: 'f' }; break; }
            }
          }
        }
        if (hit) {
          out += '<span class="' + hit.cls + '">' + html(hit.w) + '</span>';
          i += hit.w.length;
          continue;
        }
        let j = i;
        while (j < n && isWordChar(line[j])) j++;
        out += html(line.slice(i, j));
        i = j;
        continue;
      }
      // 一般字符
      out += '<span class="o">' + html(c) + '</span>';
      i++;
    }
    return out;
  }
  Z.tokenizeLine = tokenizeLine;

  /* ---------------- 状态 ---------------- */
  const S = (Z.state = {
    tabs: [],
    active: null,
    seq: 1,
    rootDir: '',
    curDir: '',
    treeCache: new Map(),
    problems: [],
    artifacts: [],
    engine: null,
    target: 'x86-64',
    fontSize: 13,
    wrap: false,
    lastRun: null,
    busy: false,
    dockTab: 'output'
  });

  const FONT_MIN = 11, FONT_MAX = 20;

  /* ---------------- DOM 引用 ---------------- */
  const code = $('code');
  const hl = $('hl');
  const gutter = $('gutter');
  const lineHl = $('lineHl');

  let gutterCount = -1;

  /* ---------------- 编辑器渲染 ---------------- */
  function renderHighlight() {
    const text = code.value;
    const lines = text.split('\n');
    let buf = '';
    for (let i = 0; i < lines.length; i++) {
      const t = tokenizeLine(lines[i]);
      buf += (t || '') + (i < lines.length - 1 ? '\n' : '');
    }
    hl.innerHTML = buf + '\n';
    syncScroll();
  }

  function renderGutter() {
    const n = code.value.split('\n').length;
    if (gutterCount !== n) {
      let buf = '';
      for (let i = 1; i <= n; i++) buf += '<div class="gl" data-line="' + i + '">' + i + '</div>';
      gutter.innerHTML = buf;
      gutterCount = n;
      const digits = String(n).length;
      gutter.style.width = Math.max(48, digits * 9 + 26) + 'px';
    }
    markCurrentLine();
  }

  function markCurrentLine() {
    const pos = code.selectionStart;
    const before = code.value.slice(0, pos);
    const line = before.split('\n').length;
    const col = pos - before.lastIndexOf('\n');
    const lh = S.fontSize * 1.615;
    lineHl.style.display = 'block';
    lineHl.style.height = lh.toFixed(1) + 'px';
    lineHl.style.top = (10 + (line - 1) * lh - code.scrollTop).toFixed(1) + 'px';
    const g = gutter.querySelector('.gl.cur');
    if (g) g.classList.remove('cur');
    const cur = gutter.querySelector('.gl[data-line="' + line + '"]');
    if (cur) cur.classList.add('cur');
    $('sbCursor').textContent = '行 ' + line + '，列 ' + col;
    const selLen = code.selectionEnd - code.selectionStart;
    $('sbSel').textContent = selLen > 0 ? '选中 ' + selLen + ' 字' : '未选中';
  }

  function syncScroll() {
    hl.scrollTop = code.scrollTop;
    hl.scrollLeft = code.scrollLeft;
    gutter.scrollTop = code.scrollTop;
    markCurrentLine();
  }

  Z.applyFont = function () {
    const f = S.fontSize;
    code.style.fontSize = f + 'px';
    code.style.lineHeight = (f * 1.615).toFixed(1) + 'px';
    hl.style.fontSize = f + 'px';
    hl.style.lineHeight = (f * 1.615).toFixed(1) + 'px';
    gutter.style.fontSize = f + 'px';
    gutter.style.lineHeight = (f * 1.615).toFixed(1) + 'px';
    markCurrentLine();
  };

  Z.applyWrap = function () {
    const w = S.wrap ? 'pre-wrap' : 'pre';
    code.style.whiteSpace = w;
    hl.style.whiteSpace = w;
    code.setAttribute('wrap', S.wrap ? 'soft' : 'off');
  };

  /* ---------------- 标签 / 文档 ---------------- */
  function activeTab() {
    return S.tabs.find((t) => t.id === S.active) || null;
  }
  Z.activeTab = activeTab;

  function tabDirty(t) {
    return t.content !== t.saved;
  }

  Z.newDoc = function (name, content) {
    const t = {
      id: ++S.seq,
      path: '',
      name: name || '未命名' + S.seq + '.zc',
      content: content || '',
      saved: content || '',
      scroll: 0
    };
    S.tabs.push(t);
    Z.activate(t.id);
    return t;
  };

  Z.openPath = async function (path) {
    const exist = S.tabs.find((t) => t.path && t.path.toLowerCase() === path.toLowerCase());
    if (exist) { Z.activate(exist.id); return exist; }
    const r = await Z.call('zhc_fs_read', { path });
    const t = {
      id: ++S.seq,
      path: r.path,
      name: r.name,
      content: r.content,
      saved: r.content,
      scroll: 0
    };
    S.tabs.push(t);
    Z.activate(t.id);
    Z.pushRecent(r.path);
    return t;
  };

  Z.activate = function (id) {
    const t = S.tabs.find((x) => x.id === id);
    if (!t) return;
    const prev = activeTab();
    if (prev) prev.scroll = code.scrollTop;
    S.active = id;
    code.value = t.content;
    renderHighlight();
    renderGutter();
    renderTabs();
    renderCrumb();
    $('emptyState').classList.toggle('show', S.tabs.length === 0);
    code.scrollTop = t.scroll || 0;
    syncScroll();
    updateStatus();
    $('convName').value = (t.name || 'main').replace(/\.[^.]+$/, '');
  };

  Z.closeTab = function (id) {
    const t = S.tabs.find((x) => x.id === id);
    if (!t) return;
    if (tabDirty(t)) {
      Z.confirmBox('「' + t.name + '」有未保存的修改，确定关闭？', () => doClose(id));
      return;
    }
    doClose(id);
  };

  function doClose(id) {
    const idx = S.tabs.findIndex((x) => x.id === id);
    if (idx < 0) return;
    S.tabs.splice(idx, 1);
    if (S.active === id) {
      const next = S.tabs[idx] || S.tabs[idx - 1] || null;
      S.active = next ? next.id : null;
      if (next) Z.activate(next.id);
      else {
        code.value = '';
        S.active = null;
        renderHighlight(); renderGutter(); renderTabs(); renderCrumb();
        $('emptyState').classList.add('show');
        updateStatus();
      }
    } else {
      renderTabs();
    }
  }

  function renderTabs() {
    const box = $('tabs');
    let buf = '';
    for (const t of S.tabs) {
      buf +=
        '<div class="tab' + (t.id === S.active ? ' active' : '') + '" data-id="' + t.id + '" title="' + html(t.path || t.name) + '">' +
        '<span class="t-name">' + html(t.name) + '</span>' +
        (tabDirty(t) ? '<span class="dirty"></span>' : '') +
        '<span class="t-close" data-close="' + t.id + '"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><use href="#i-x"/></svg></span>' +
        '</div>';
    }
    box.innerHTML = buf;
  }

  function renderCrumb() {
    const t = activeTab();
    const box = $('crumb');
    if (!t) {
      box.innerHTML = '<span class="cur">未打开文件</span><span class="spacer"></span><span class="lang-chip">ZHC</span>';
      return;
    }
    const parts = (t.path || t.name).split(/[\\/]/).filter(Boolean);
    let buf = '';
    const max = 6;
    const slice = parts.length > max ? parts.slice(parts.length - max) : parts;
    if (parts.length > max) buf += '<span class="sep">…</span><span class="sep">›</span>';
    slice.forEach((p, i) => {
      const last = i === slice.length - 1;
      buf += '<span class="' + (last ? 'cur' : '') + '">' + html(p) + '</span>';
      if (!last) buf += '<span class="sep">›</span>';
    });
    buf += '<span class="spacer"></span>';
    buf += '<span class="lang-chip">ZHC · ' + S.target + '</span>';
    box.innerHTML = buf;
  }
  Z.renderCrumb = renderCrumb;

  /* ---------------- 状态栏 ---------------- */
  function updateStatus() {
    const t = activeTab();
    $('sbFileName').textContent = t ? t.name + (tabDirty(t) ? ' ●' : '') : '未命名.zc';
    $('sbTargetName').textContent = S.target;
    $('sbChars').textContent = (t ? t.content.length : 0) + ' 字';
    $('sbProblems').textContent = '问题 ' + S.problems.length;
    const errs = S.problems.filter((p) => p.kind === 'err').length;
    $('sbProblems').className = 'sb-item' + (errs ? ' err' : '');
    const badge = $('probBadge');
    badge.textContent = String(S.problems.length);
    badge.classList.toggle('hidden', S.problems.length === 0);
    $('probCount').textContent = String(S.problems.length);
    $('probCount').className = 'num' + (S.problems.length ? '' : ' zero');
    $('artCount').textContent = String(S.artifacts.length);
    $('artCount').className = 'num' + (S.artifacts.length ? '' : ' zero');
    const ed = $('engineDot');
    const et = $('engineText');
    if (S.engine && S.engine.ok) {
      ed.className = 'engine-dot is-ok';
      et.textContent = S.engine.version || '内核就绪';
      $('sbEngineText').textContent = '内核 ' + String(S.engine.version || '').replace(/^ZHC\s*/i, '');
    } else if (S.engine === false) {
      ed.className = 'engine-dot is-err';
      et.textContent = '内核不可用';
      $('sbEngineText').textContent = '内核 不可用';
    } else {
      ed.className = 'engine-dot is-busy';
      et.textContent = '检测中';
    }
  }
  Z.updateStatus = updateStatus;

  Z.setState = function (txt, cls) {
    const el = $('sbState');
    el.textContent = txt;
    el.className = 'sb-item' + (cls ? ' ' + cls : '');
  };

  Z.busy = function (on) {
    S.busy = !!on;
    const ed = $('engineDot');
    if (on) ed.className = 'engine-dot is-busy';
    document.querySelectorAll('.pill-btn').forEach((b) => (b.style.opacity = on ? '.55' : ''));
  };

  /* ---------------- 输出面板 ---------------- */
  Z.out = function (line, cls) {
    const box = $('out');
    const first = box.dataset.init !== '1';
    if (first) { box.innerHTML = ''; box.dataset.init = '1'; }
    const el = document.createElement('div');
    if (cls) el.className = cls;
    el.textContent = line;
    box.appendChild(el);
    box.scrollTop = box.scrollHeight;
  };

  Z.outClear = function () {
    const box = $('out');
    box.innerHTML = '';
    box.dataset.init = '0';
  };

  // keep=true：把本次标题钉住，后续 Z.out() 首行不再清空面板，避免标题被输出覆盖
  Z.outHead = function (txt, cls, keep) {
    const box = $('out');
    const el = document.createElement('div');
    el.className = 'run-head ' + (cls || '');
    el.textContent = txt;
    box.appendChild(el);
    if (keep) box.dataset.init = '1';
    box.scrollTop = box.scrollHeight;
  };

  Z.setDock = function (tab) {
    S.dockTab = tab;
    document.querySelectorAll('.dock-tab').forEach((b) => b.classList.toggle('active', b.dataset.dock === tab));
    document.querySelectorAll('.dock-pane').forEach((p) => p.classList.toggle('active', p.id === 'dock-' + tab));
    $('dock').classList.remove('collapsed');
    S.dockCollapsed = false;
  };

  /// 底部面板折叠状态统一由这里维护：force=true 折叠、false 展开、不传则取反。
  Z.toggleDock = function (force) {
    const d = $('dock');
    const next = typeof force === 'boolean' ? force : !d.classList.contains('collapsed');
    d.classList.toggle('collapsed', next);
    S.dockCollapsed = next;
    return next;
  };

  /* ---------------- 问题 ---------------- */
  Z.setProblems = function (list) {
    S.problems = list || [];
    const box = $('probListSide');
    const dock = $('probListDock');
    if (!S.problems.length) {
      const empty = '<div class="idle-hint" style="height:180px"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><use href="#i-check"/></svg><span>没有发现问题</span></div>';
      box.innerHTML = empty; dock.innerHTML = empty;
    } else {
      let buf = '';
      for (let i = 0; i < S.problems.length; i++) {
        const p = S.problems[i];
        buf +=
          '<div class="prob ' + (p.kind || 'err') + '" data-idx="' + i + '">' +
          '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><use href="#' + (p.kind === 'warn' ? 'i-warn' : p.kind === 'info' ? 'i-info' : 'i-warn') + '"/></svg>' +
          '<div><div class="p-msg">' + html(p.msg) + '</div>' +
          (p.line ? '<div class="p-loc">第 ' + p.line + ' 行' + (p.code ? ' · ' + html(p.code) : '') + '</div>' : (p.code ? '<div class="p-loc">' + html(p.code) + '</div>' : '')) +
          '</div></div>';
      }
      box.innerHTML = buf; dock.innerHTML = buf;
    }
    updateStatus();
  };

  Z.gotoLine = function (n) {
    const lines = code.value.split('\n');
    n = Math.max(1, Math.min(n | 0, lines.length));
    let pos = 0;
    for (let i = 0; i < n - 1; i++) pos += lines[i].length + 1;
    code.focus();
    code.setSelectionRange(pos, pos + (lines[n - 1] || '').length);
    const lh = S.fontSize * 1.615;
    code.scrollTop = Math.max(0, (n - 4) * lh);
    syncScroll();
  };

  /* ---------------- 解析中文报错 ---------------- */
  Z.parseProblems = function (stderr) {
    const out = [];
    if (!stderr) return out;
    const lines = String(stderr).split(/\r?\n/);
    for (const raw of lines) {
      const line = raw.trim();
      if (!line) continue;
      const m = line.match(/第\s*(\d+)\s*行[：:]\s*(.*)$/);
      if (m) {
        const body = m[2].trim();
        const mc = body.match(/\[(E\d{3})\]/);
        out.push({ kind: 'err', line: parseInt(m[1], 10), code: mc ? mc[1] : '', msg: body });
      } else {
        const mc = line.match(/\[(E\d{3})\]\s*(.*)$/);
        if (mc) out.push({ kind: 'err', line: 0, code: mc[1], msg: mc[2] });
      }
    }
    return out;
  };

  /* ---------------- 文件树 ---------------- */
  function iconFor(name, isDir) {
    if (isDir) return 'i-folder';
    return 'i-files';
  }

  Z.loadRoot = async function (dir) {
    const r = await Z.call('zhc_fs_list', { dir: dir || null });
    S.rootDir = r.dir;
    S.curDir = r.dir;
    $('treeRoot').textContent = r.dir;
    await renderTree();
  };

  async function renderTree() {
    const box = $('tree');
    box.innerHTML = '<div class="idle-hint" style="height:120px"><span class="spin"></span></div>';
    let root;
    try {
      root = await Z.call('zhc_fs_list', { dir: S.rootDir });
    } catch (e) {
      box.innerHTML = '<div class="idle-hint" style="height:120px"><span>' + html(fmtErr(e)) + '</span></div>';
      return;
    }
    box.innerHTML = '';
    const rootRow = rowFor(root, 0, true, 0);
    box.appendChild(rootRow);
    bindDir(rootRow, root.dir, 0);
    rootRow.click();
  }

  const NOISE_DIRS = ['__pycache__', '.git', '.svn', '.idea', '.vscode', 'node_modules', '.venv', 'venv', 'target', 'dist', '.cache'];
  function isNoiseDir(name) {
    const n = String(name || '').toLowerCase();
    if (NOISE_DIRS.indexOf(n) >= 0) return true;
    return n.charAt(0) === '_' && n.charAt(1) === '_';
  }

  function fmtSize(n) {
    if (!n) return '';
    if (n < 1024) return n + 'B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + 'K';
    return (n / 1048576).toFixed(1) + 'M';
  }
  Z.fmtSize = fmtSize;

  function rowFor(item, depth, isDir, size) {
    const el = document.createElement('div');
    el.className = 'tree-row';
    el.style.paddingLeft = 8 + depth * 14 + 'px';
    el.dataset.dir = isDir ? '1' : '0';
    el.dataset.path = isDir ? (item.dir || '') : (item.path || '');
    let caret = '';
    if (isDir) {
      caret = '<span class="caret"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" style="width:9px;height:9px"><use href="#i-chev-r"/></svg></span>';
    }
    el.innerHTML =
      caret +
      '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><use href="#' + iconFor(item.name, isDir) + '"/></svg>' +
      '<span class="tw">' + html(item.name) + '</span>' +
      (!isDir && size ? '<span class="sz">' + fmtSize(size) + '</span>' : '');
    return el;
  }

  async function openFileRow(path, row) {
    try {
      await Z.openPath(path);
      markActiveRow(path);
      document.querySelectorAll('#tree .tree-row').forEach((r) => r.classList.remove('active'));
      if (row) row.classList.add('active');
    } catch (e) { Z.toast(fmtErr(e), 'err'); }
  }
  Z.openFileRow = openFileRow;

  function bindDir(row, dirPath, depth) {
    let loaded = false;
    let holder = null;
    row.addEventListener('click', async () => {
      const caret = row.querySelector('.caret');
      if (loaded) {
        if (holder) holder.remove();
        holder = null; loaded = false;
        if (caret) caret.classList.remove('open');
        return;
      }
      try {
        const sub = await Z.call('zhc_fs_list', { dir: dirPath });
        holder = document.createElement('div');
        holder.className = 'tree-kids';
        holder.dataset.for = dirPath;
        row.after(holder);
        const kids = [];
        for (const d of sub.dirs || []) { if (isNoiseDir(d)) continue; kids.push({ name: d, isDir: true, dir: sub.dir + '\\' + d }); }
        for (const f of sub.files || []) kids.push({ name: f.name, isDir: false, path: sub.dir + '\\' + f.name, size: f.size });
        if (!kids.length) {
          const e2 = document.createElement('div');
          e2.className = 'tree-row empty';
          e2.style.paddingLeft = 8 + (depth + 1) * 14 + 'px';
          e2.textContent = '（空）';
          holder.appendChild(e2);
        }
        for (const k of kids) {
          const r = rowFor(k, depth + 1, k.isDir, k.size);
          holder.appendChild(r);
          if (k.isDir) bindDir(r, k.dir, depth + 1);
          else r.addEventListener('click', (ev) => { ev.stopPropagation(); openFileRow(k.path, r); });
        }
        loaded = true;
        if (caret) caret.classList.add('open');
      } catch (e) { Z.toast(fmtErr(e), 'err'); }
    });
  }

  function cssEsc(s) { return String(s).replace(/["\\]/g, '\\$&'); }

  function markActiveRow(path) {
    document.querySelectorAll('#tree .tree-row').forEach((r) => {
      r.classList.toggle('active', (r.dataset.path || '').toLowerCase() === String(path).toLowerCase());
    });
  }
  Z.markActiveRow = markActiveRow;

  Z.reloadTree = async function () {
    if (!S.rootDir) return;
    try { await renderTree(); } catch (e) { Z.toast(fmtErr(e), 'err'); }
  };

  /* ---------------- 保存 ---------------- */
  Z.saveTab = async function () {
    const t = activeTab();
    if (!t) { Z.toast('没有打开的文件', 'warn'); return; }
    if (!t.path) { Z.askSaveAs(); return; }
    try {
      const r = await Z.call('zhc_fs_write', { path: t.path, content: t.content });
      t.saved = t.content;
      t.name = r.name || t.name;
      renderTabs(); updateStatus(); renderCrumb();
      Z.toast('已保存 ' + t.name + '（' + r.bytes + ' 字节）', 'ok');
      Z.pushRecent(t.path);
      Z.reloadTree();
    } catch (e) { Z.toast(fmtErr(e), 'err'); }
  };

  /* ---------------- 最近文件 ---------------- */
  const RECENT_KEY = 'zhc.recent.v2';
  Z.recent = function () {
    try { return JSON.parse(localStorage.getItem(RECENT_KEY) || '[]'); } catch (_) { return []; }
  };
  Z.pushRecent = function (p) {
    let a = Z.recent().filter((x) => x.toLowerCase() !== String(p).toLowerCase());
    a.unshift(p);
    a = a.slice(0, 8);
    try { localStorage.setItem(RECENT_KEY, JSON.stringify(a)); } catch (_) {}
  };

  /* ---------------- 编辑器事件 ---------------- */
  let renderTimer = null;
  code.addEventListener('input', () => {
    const t = activeTab();
    if (t) { t.content = code.value; }
    clearTimeout(renderTimer);
    renderTimer = setTimeout(() => {
      renderHighlight(); renderGutter(); updateStatus(); renderTabs();
    }, 20);
  });

  code.addEventListener('scroll', syncScroll);
  code.addEventListener('click', markCurrentLine);
  code.addEventListener('keyup', markCurrentLine);
  code.addEventListener('select', markCurrentLine);

  code.addEventListener('keydown', (e) => {
    // Tab 缩进 / 反缩进
    if (e.key === 'Tab') {
      e.preventDefault();
      const st = code.selectionStart, en = code.selectionEnd;
      if (st === en && !e.shiftKey) {
        insertText('    ');
      } else {
        const v = code.value;
        const before = v.slice(0, st);
        const lineStart = before.lastIndexOf('\n') + 1;
        const block = v.slice(lineStart, en);
        const lines = block.split('\n');
        const next = e.shiftKey
          ? lines.map((l) => l.replace(/^ {1,4}/, '')).join('\n')
          : lines.map((l) => '    ' + l).join('\n');
        code.value = v.slice(0, lineStart) + next + v.slice(en);
        code.setSelectionRange(lineStart, lineStart + next.length);
        code.dispatchEvent(new Event('input'));
      }
      return;
    }
    // 自动配对括号
    const pairs = { '(': ')', '（': '）', '"': '"', '“': '”', '「': '」' };
    if (pairs[e.key] && code.selectionStart === code.selectionEnd) {
      const nc = pairs[e.key];
      e.preventDefault();
      insertText(e.key + nc, 1);
      return;
    }
    if (e.key === 'Enter') {
      const v = code.value, st = code.selectionStart;
      const lineStart = v.lastIndexOf('\n', st - 1) + 1;
      const cur = v.slice(lineStart, st);
      const indent = (cur.match(/^[ ]*/) || [''])[0];
      const needMore = /(则|结束|循环|函数|\()\s*$/.test(cur) && !/结束\s*$/.test(cur);
      e.preventDefault();
      if (needMore) {
        insertText('\n' + indent + '    ');
      } else if (/结束\s*$/.test(cur) && indent.length >= 4) {
        insertText('\n' + indent.slice(4));
      } else {
        insertText('\n' + indent);
      }
      return;
    }
  });

  function insertText(txt, caretBack) {
    const st = code.selectionStart, en = code.selectionEnd;
    const v = code.value;
    code.value = v.slice(0, st) + txt + v.slice(en);
    const pos = st + txt.length - (caretBack || 0);
    code.setSelectionRange(pos, pos);
    code.dispatchEvent(new Event('input'));
  }
  Z.insertText = insertText;

  Z.replaceSelection = function (txt) {
    const st = code.selectionStart, en = code.selectionEnd;
    const v = code.value;
    code.value = v.slice(0, st) + txt + v.slice(en);
    const pos = st + txt.length;
    code.setSelectionRange(pos, pos);
    code.dispatchEvent(new Event('input'));
    code.focus();
  };

  /* ---------------- 查找 ---------------- */
  const findState = { idx: -1, hits: [] };

  Z.openFind = function (withReplace) {
    const bar = $('findbar');
    bar.classList.add('show');
    $('findInput').focus();
    $('findInput').select();
    if (withReplace) $('replaceInput').focus();
  };
  Z.closeFind = function () { $('findbar').classList.remove('show'); };

  function doFind(forward) {
    const q = $('findInput').value;
    if (!q) { $('findCnt').textContent = '0/0'; return; }
    const v = code.value;
    findState.hits = [];
    let i = v.indexOf(q);
    while (i >= 0 && findState.hits.length < 5000) {
      findState.hits.push(i);
      i = v.indexOf(q, i + Math.max(1, q.length));
    }
    if (!findState.hits.length) {
      $('findCnt').textContent = '0/0';
      return;
    }
    const cur = code.selectionStart;
    let target = findState.hits.findIndex((p) => (forward ? p > cur : p < cur));
    if (target < 0) target = forward ? 0 : findState.hits.length - 1;
    const pos = findState.hits[target];
    code.focus();
    code.setSelectionRange(pos, pos + q.length);
    const lh = S.fontSize * 1.615;
    const lineNo = code.value.slice(0, pos).split('\n').length;
    if (lineNo * lh < code.scrollTop + 20 || lineNo * lh > code.scrollTop + code.clientHeight - 40) {
      code.scrollTop = Math.max(0, (lineNo - 5) * lh);
    }
    syncScroll();
    $('findCnt').textContent = (target + 1) + '/' + findState.hits.length;
  }

  $('findInput').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { e.preventDefault(); doFind(!e.shiftKey); }
    if (e.key === 'Escape') Z.closeFind();
  });
  $('findNext').addEventListener('click', () => doFind(true));
  $('findPrev').addEventListener('click', () => doFind(false));
  $('findClose').addEventListener('click', () => Z.closeFind());
  $('replaceOne').addEventListener('click', () => {
    const q = $('findInput').value, r = $('replaceInput').value;
    if (!q) return;
    const st = code.selectionStart, en = code.selectionEnd;
    if (code.value.slice(st, en) === q) {
      code.value = code.value.slice(0, st) + r + code.value.slice(en);
      code.setSelectionRange(st + r.length, st + r.length);
      code.dispatchEvent(new Event('input'));
    }
    doFind(true);
  });
  $('replaceAll').addEventListener('click', () => {
    const q = $('findInput').value, r = $('replaceInput').value;
    if (!q) return;
    const n = code.value.split(q).length - 1;
    if (!n) { Z.toast('没有匹配项', 'warn'); return; }
    code.value = code.value.split(q).join(r);
    code.dispatchEvent(new Event('input'));
    Z.toast('已替换 ' + n + ' 处', 'ok');
    doFind(true);
  });

  /* ---------------- 确认框 ---------------- */
  Z.confirmBox = function (msg, onOk) {
    if (window.confirm(msg)) onOk();
  };

  /* ---------------- 命令表 ---------------- */
  Z.cmds = new Map();
  Z.cmd = function (id, title, key, run) {
    Z.cmds.set(id, { id, title, key, run });
  };
  Z.run = function (id) {
    const c = Z.cmds.get(id);
    if (!c) { Z.toast('未注册的命令：' + id, 'err'); return; }
    try {
      const r = c.run();
      if (r && r.catch) r.catch((e) => Z.toast(fmtErr(e), 'err'));
    } catch (e) { Z.toast(fmtErr(e), 'err'); }
  };

  /* ---------------- 侧栏 ---------------- */
  Z.showPanel = function (id) {
    document.querySelectorAll('.act-btn[data-panel]').forEach((b) => b.classList.toggle('active', b.dataset.panel === id));
    document.querySelectorAll('.panel').forEach((p) => p.classList.toggle('active', p.id === 'panel-' + id));
    $('body').classList.remove('side-hidden');
    Z.state.panel = id;
  };

  Z.toggleSidebar = function () {
    const b = $('body');
    b.classList.toggle('side-hidden');
  };

  /* ---------------- 主题 ---------------- */
  Z.setTheme = function (t) {
    document.documentElement.setAttribute('data-theme', t);
    try { localStorage.setItem('zhc.theme', t); } catch (_) {}
    const btn = $('btnTheme');
    if (btn) btn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><use href="#' + (t === 'dark' ? 'i-moon' : 'i-sun') + '"/></svg>';
    S.theme = t;
  };
  Z.toggleTheme = function () { Z.setTheme(S.theme === 'dark' ? 'light' : 'dark'); };

  /* ---------------- 初始化（分片：由 app-ui.js 完成菜单/智能体/转换） ---------------- */
  Z.boot = async function () {
    // 主题 / 字号还原
    let theme = 'dark';
    try { theme = localStorage.getItem('zhc.theme') || 'dark'; } catch (_) {}
    Z.setTheme(theme);
    try {
      const fs = parseInt(localStorage.getItem('zhc.fontSize') || '13', 10);
      if (fs >= FONT_MIN && fs <= FONT_MAX) S.fontSize = fs;
    } catch (_) {}
    Z.applyFont();
    Z.applyWrap();

    // 欢迎页
    $('emptyState').classList.add('show');
    Z.outHead('ZHC Studio 2.0 · 老孟中文编程');
    Z.out('内核调用链：壳 → python -X utf8 → zhc.py → 中文回显', 'ln-dim');
    Z.out('Ctrl+Shift+P 命令面板 · Ctrl+Enter 运行 · Ctrl+Shift+B 诊断 · Ctrl+Shift+T 转换中心', 'ln-dim');

    // 内核探测
    updateStatus();
    try {
      const v = await Z.call('zhc_version');
      S.engine = { ok: !!v.ok, version: v.version, zhc: v.zhc, python: v.python };
      Z.out('', '');
      Z.out('内核：' + (v.version || '(无版本输出)'), v.ok ? 'ln-ok' : 'ln-err');
      Z.out('路径：' + v.zhc, 'ln-dim');
    } catch (e) {
      S.engine = false;
      Z.out('内核探测失败：' + fmtErr(e), 'ln-err');
    }
    updateStatus();

    // 文件树根 = 工程内「示例」目录（缺失时回退到工程根）
    if (S.engine && S.engine.zhc) {
      const p = S.engine.zhc.replace(/[\\/][^\\/]+$/, '');
      let root = p;
      try {
        const t = await Z.call('zhc_fs_list', { dir: p.replace(/[\\/]+$/, '') + '\\示例' });
        if (t && t.dir) root = t.dir;
      } catch (_) {}
      try {
        await Z.loadRoot(root);
        Z.out('工作区：' + root, 'ln-dim');
      } catch (e) { Z.toast('加载工作区失败：' + fmtErr(e), 'err'); }
    } else {
      try { await Z.loadRoot(''); } catch (_) {}
    }

    // 空标签页 → 显示欢迎
    if (!S.tabs.length) {
      renderTabs(); renderCrumb(); updateStatus();
    }
  };
})();
