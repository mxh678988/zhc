/* ============================================================
   ZHC Studio 2.0 · 界面层 A：命令注册 / 菜单栏 / 命令面板
   ============================================================ */
(function () {
  'use strict';
  const Z = window.Z;
  const S = Z.state;
  const $ = Z.$, html = Z.html;
  const svg = (id, cls) =>
    '<svg class="' + (cls || '') + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><use href="#' + id + '"/></svg>';
  Z.svg = svg;

  const LIST = [];
  function reg(id, title, key, run) {
    LIST.push({ id: id, title: title, key: key, icon: arguments[4] || '' });
    Z.cmd(id, title, key, run);
  }
  Z.cmdList = LIST;

  /* ---------------- 命令注册 ---------------- */
  reg('file.new', '新建文件', 'Ctrl+N', () => { Z.newDoc('未命名.zc', ''); $('code').focus(); }, 'i-file-plus');
  reg('file.open', '打开文件…', 'Ctrl+O', () => Z.openModal('open'), 'i-folder-open');
  reg('file.save', '保存', 'Ctrl+S', () => Z.saveTab(), 'i-save');
  reg('file.saveAs', '另存为…', 'Ctrl+Shift+S', () => Z.openModal('saveAs'));
  reg('file.close', '关闭当前标签', 'Ctrl+W', () => { if (S.active) Z.closeTab(S.active); });
  reg('file.closeAll', '关闭全部标签', '', () => { [...S.tabs].forEach((t) => Z.closeTab(t.id)); });
  reg('file.sample', '载入官方示例…', '', () => Z.openSample(), 'i-book');
  reg('edit.undo', '撤销', 'Ctrl+Z', () => { $('code').focus(); document.execCommand('undo'); $('code').dispatchEvent(new Event('input')); });
  reg('edit.redo', '重做', 'Ctrl+Y', () => { $('code').focus(); document.execCommand('redo'); $('code').dispatchEvent(new Event('input')); });
  reg('edit.selectAll', '全选', 'Ctrl+A', () => { const c = $('code'); c.focus(); c.select(); });
  reg('edit.find', '查找', 'Ctrl+F', () => Z.openFind(false), 'i-search');
  reg('edit.replace', '查找并替换', 'Ctrl+H', () => Z.openFind(true));
  reg('edit.goto', '转到行…', 'Ctrl+G', () => { const n = window.prompt('转到行号：', '1'); if (n) Z.gotoLine(parseInt(n, 10) || 1); });
  reg('edit.indent', '整理缩进（4 空格）', '', () => Z.indentAll());
  reg('view.explorer', '资源管理器', '', () => Z.showPanel('explorer'), 'i-files');
  reg('view.search', '全局查找', 'Ctrl+Shift+F', () => { Z.showPanel('search'); $('gSearchInput').focus(); });
  reg('view.problems', '问题', 'Ctrl+Shift+M', () => Z.showPanel('problems'), 'i-warn');
  reg('view.agent', '智能体', 'Ctrl+J', () => { Z.showPanel('agent'); $('agentInput').focus(); }, 'i-bot');
  reg('view.convert', '转换中心', 'Ctrl+Shift+T', () => Z.showPanel('convert'), 'i-box');
  reg('view.sidebar', '显示/隐藏侧边栏', 'Ctrl+B', () => Z.toggleSidebar());
  reg('view.theme', '切换主题', '', () => Z.toggleTheme(), 'i-sun');
  reg('view.fontUp', '放大字号', 'Ctrl+=', () => Z.zoomFont(1));
  reg('view.fontDown', '缩小字号', 'Ctrl+-', () => Z.zoomFont(-1));
  reg('view.fontReset', '重置字号', 'Ctrl+0', () => Z.zoomFont(0));
  reg('view.wrap', '自动换行', 'Alt+Z', () => { S.wrap = !S.wrap; Z.applyWrap(); Z.toast(S.wrap ? '已开启自动换行' : '已关闭自动换行', 'info'); });
  reg('view.dock', '折叠/展开输出面板', 'Ctrl+`', () => Z.toggleDock());
  reg('run.run', '编译并运行', 'Ctrl+Enter', () => Z.doRun(), 'i-play');
  reg('run.check', '语法诊断', 'Ctrl+Shift+B', () => Z.doCheck(), 'i-check');
  reg('run.clear', '清空输出', '', () => { Z.outClear(); Z.outHead('输出已清空'); }, 'i-trash');
  reg('run.copy', '复制输出内容', '', () => Z.copyOut(), 'i-copy');
  reg('target.x86', '目标：x86-64 原生', '', () => Z.setTarget('x86-64'));
  reg('target.wasi', '目标：wasm32-wasi', '', () => Z.setTarget('wasm32-wasi'));
  reg('target.unknown', '目标：wasm32-unknown-unknown', '', () => Z.setTarget('wasm32-unknown-unknown'));
  reg('convert.build', '开始转换', 'Ctrl+Alt+B', () => Z.doBuild(), 'i-hammer');
  reg('convert.reveal', '打开产物所在目录', '', () => Z.revealLast(), 'i-external');
  reg('convert.api', '内核 API 清单', '', () => Z.showApi());
  reg('convert.version', '内核版本信息', '', () => Z.showVersion());
  reg('agent.open', '打开智能体对话', '', () => Z.showPanel('agent'));
  reg('agent.fix', '一键诊断并修复', '', () => Z.agentAsk('诊断并修复当前文件'), 'i-sparkle');
  reg('agent.explain', '解释选中代码', '', () => Z.agentAsk('解释选中的代码'));
  reg('agent.gen', '让智能体写程序…', '', () => { Z.showPanel('agent'); const a = $('agentInput'); a.value = '写一个求素数的程序'; a.focus(); });
  reg('agent.export', '把选中内容导出为表格（xlsx）', '', async () => {
    Z.showPanel('agent');
    const q = '把选中的表格导出成 xlsx';
    agentSay('user', q);
    agentSay('bot', await exportViaBridge(q));
  }, 'i-files');
  reg('agent.exportDoc', '把选中内容导出为文档（docx）', '', async () => {
    Z.showPanel('agent');
    const q = '把选中的表格导出成 docx';
    agentSay('user', q);
    agentSay('bot', await exportViaBridge(q));
  }, 'i-files');
  reg('help.manual', '语言手册', 'F1', () => Z.showManual(), 'i-book');
  reg('help.builtins', '内置函数表', '', () => Z.showBuiltins());
  reg('help.errors', '错误码表', '', () => Z.showErrors());
  reg('help.keys', '快捷键一览', '', () => Z.showKeys());
  reg('help.about', '关于 ZHC Studio', '', () => Z.showAbout(), 'i-info');

  /* ---------------- 菜单数据 ---------------- */
  function recentSub() {
    const r = Z.recent();
    if (!r.length) return [{ label: '（暂无记录）', disabled: true }];
    return r.map((p) => ({
      label: p.split(/[\\/]/).pop(),
      hint: p,
      run: () => Z.openPath(p).then(() => Z.markActiveRow(p)).catch((e) => Z.toast(Z.fmtErr(e), 'err'))
    }));
  }
  function sampleSub() {
    const list = Z.samples || [];
    if (!list.length) return [{ label: '（正在读取示例目录…）', disabled: true }];
    return list.map((s) => ({ label: s.replace(/\.zc$/i, ''), hint: s, run: () => Z.openSampleFile(s) }));
  }

  const MENUS = [
    { label: '文件', items: () => [
      { label: '新建文件', key: 'Ctrl+N', cmd: 'file.new', icon: 'i-file-plus' },
      { label: '打开文件…', key: 'Ctrl+O', cmd: 'file.open', icon: 'i-folder-open' },
      { label: '保存', key: 'Ctrl+S', cmd: 'file.save', icon: 'i-save' },
      { label: '另存为…', key: 'Ctrl+Shift+S', cmd: 'file.saveAs' },
      { sep: 1 },
      { label: '最近打开', sub: recentSub, icon: 'i-time' },
      { label: '载入官方示例', sub: sampleSub, icon: 'i-book' },
      { sep: 1 },
      { label: '关闭标签', key: 'Ctrl+W', cmd: 'file.close' },
      { label: '关闭全部标签', cmd: 'file.closeAll' }
    ] },
    { label: '编辑', items: () => [
      { label: '撤销', key: 'Ctrl+Z', cmd: 'edit.undo' },
      { label: '重做', key: 'Ctrl+Y', cmd: 'edit.redo' },
      { sep: 1 },
      { label: '全选', key: 'Ctrl+A', cmd: 'edit.selectAll' },
      { label: '查找', key: 'Ctrl+F', cmd: 'edit.find', icon: 'i-search' },
      { label: '查找并替换', key: 'Ctrl+H', cmd: 'edit.replace' },
      { label: '转到行…', key: 'Ctrl+G', cmd: 'edit.goto' },
      { sep: 1 },
      { label: '整理缩进', cmd: 'edit.indent' }
    ] },
    { label: '视图', items: () => [
      { label: '资源管理器', cmd: 'view.explorer', checked: S.panel === 'explorer' },
      { label: '显示/隐藏侧边栏', key: 'Ctrl+B', cmd: 'view.sidebar' },
      { label: '全局查找', key: 'Ctrl+Shift+F', cmd: 'view.search', checked: S.panel === 'search' },
      { label: '问题', key: 'Ctrl+Shift+M', cmd: 'view.problems', checked: S.panel === 'problems' },
      { label: '智能体', key: 'Ctrl+J', cmd: 'view.agent', checked: S.panel === 'agent' },
      { label: '转换中心', key: 'Ctrl+Shift+T', cmd: 'view.convert', checked: S.panel === 'convert' },
      { sep: 1 },
      { label: '命令面板', key: 'Ctrl+Shift+P', run: () => Z.openPalette() },
      { label: '切换主题', cmd: 'view.theme', icon: S.theme === 'dark' ? 'i-sun' : 'i-moon' },
      { label: '自动换行', key: 'Alt+Z', cmd: 'view.wrap', checked: !!S.wrap },
      { sep: 1 },
      { label: '放大字号', key: 'Ctrl+=', cmd: 'view.fontUp' },
      { label: '缩小字号', key: 'Ctrl+-', cmd: 'view.fontDown' },
      { label: '重置字号', key: 'Ctrl+0', cmd: 'view.fontReset' },
      { label: '折叠输出面板', key: 'Ctrl+`', cmd: 'view.dock' }
    ] },
    { label: '运行', items: () => [
      { label: '编译并运行', key: 'Ctrl+Enter', cmd: 'run.run', icon: 'i-play' },
      { label: '语法诊断', key: 'Ctrl+Shift+B', cmd: 'run.check', icon: 'i-check' },
      { sep: 1 },
      { label: '清空输出', cmd: 'run.clear', icon: 'i-trash' },
      { label: '复制输出内容', cmd: 'run.copy', icon: 'i-copy' }
    ] },
    { label: '转换', items: () => [
      { label: 'x86-64 原生', cmd: 'target.x86', checked: S.target === 'x86-64' },
      { label: 'wasm32-wasi', cmd: 'target.wasi', checked: S.target === 'wasm32-wasi' },
      { label: 'wasm32-unknown-unknown', cmd: 'target.unknown', checked: S.target === 'wasm32-unknown-unknown' },
      { sep: 1 },
      { label: '开始转换', key: 'Ctrl+Alt+B', cmd: 'convert.build', icon: 'i-hammer' },
      { label: '打开产物所在目录', cmd: 'convert.reveal', icon: 'i-external' },
      { sep: 1 },
      { label: '内核 API 清单', cmd: 'convert.api' },
      { label: '内核版本信息', cmd: 'convert.version' }
    ] },
    { label: '智能体', items: () => [
      { label: '打开对话', key: 'Ctrl+J', cmd: 'agent.open', icon: 'i-bot' },
      { sep: 1 },
      { label: '一键诊断并修复', cmd: 'agent.fix', icon: 'i-sparkle' },
      { label: '解释选中代码', cmd: 'agent.explain' },
      { label: '让智能体写程序…', cmd: 'agent.gen', icon: 'i-code' },
      { sep: 1 },
      { label: '把选中内容导出为表格（xlsx）', cmd: 'agent.export', icon: 'i-files' },
      { label: '把选中内容导出为文档（docx）', cmd: 'agent.exportDoc', icon: 'i-files' },
      { sep: 1 },
      { label: '清空会话', run: () => Z.agentClear() }
    ] },
    { label: '帮助', items: () => [
      { label: '语言手册', key: 'F1', cmd: 'help.manual', icon: 'i-book' },
      { label: '内置函数表', cmd: 'help.builtins' },
      { label: '错误码表', cmd: 'help.errors' },
      { label: '快捷键一览', cmd: 'help.keys' },
      { sep: 1 },
      { label: '关于 ZHC Studio', cmd: 'help.about', icon: 'i-info' }
    ] }
  ];

  /* ---------------- 菜单渲染 ---------------- */
  const popup = $('popup');
  let openIdx = -1;

  function renderMenubar() {
    const bar = $('menubar');
    let buf = '';
    for (let i = 0; i < MENUS.length; i++) {
      buf += '<button class="menu-root" data-menu="' + i + '">' + MENUS[i].label + '</button>';
    }
    bar.innerHTML = buf;
  }

  function renderItems(items, extraCls) {
    let buf = '';
    for (const it of items) {
      if (it.sep) { buf += '<div class="sep"></div>'; continue; }
      const cls = 'mi' + (it.disabled ? ' disabled' : '') + (it.checked ? ' checked' : '') + (it.sub ? ' has-sub' : '');
      const ico = it.icon ? svg(it.icon) : (it.checked ? svg('i-check') : '');
      buf +=
        '<div class="' + cls + '" data-json="' + encodeURIComponent(JSON.stringify({
          label: it.label, cmd: it.cmd || '', sub: !!it.sub
        })) + '">' +
        '<span class="ico">' + ico + '</span>' +
        '<span class="lbl">' + html(it.label) + '</span>' +
        (it.key ? '<span class="sc">' + html(it.key) + '</span>' : '') +
        (it.sub ? '<span class="sc">›</span>' : '') +
        '</div>';
    }
    return buf;
  }

  function openMenu(idx) {
    const menu = MENUS[idx];
    if (!menu) return;
    const items = menu.items();
    popup.className = 'popup show';
    popup.dataset.level = '0';
    popup.innerHTML = renderItems(items);
    const anchor = document.querySelector('.menu-root[data-menu="' + idx + '"]');
    const r = anchor.getBoundingClientRect();
    const pw = popup.offsetWidth || 240;
    const ph = popup.offsetHeight || 0;
    popup.style.left = Math.max(4, Math.min(r.left, window.innerWidth - pw - 8)) + 'px';
    let top = r.bottom + 4;
    if (ph && top + ph > window.innerHeight - 8) top = Math.max(4, window.innerHeight - ph - 8);
    popup.style.top = top + 'px';
    openIdx = idx;
    document.querySelectorAll('.menu-root').forEach((b, i) => b.classList.toggle('open', i === idx));
    // 绑定
    popup.querySelectorAll('.mi').forEach((el, i) => {
      const src = items.filter((x) => !x.sep)[i];
      if (!src) return;
      if (src.sub) {
        el.addEventListener('mouseenter', () => showSub(el, src));
        el.addEventListener('click', () => showSub(el, src));
      } else {
        el.addEventListener('mouseenter', () => hideSub());
        el.addEventListener('click', () => {
          if (src.disabled) return;
          closeMenu();
          if (src.cmd) Z.run(src.cmd);
          else if (src.run) src.run();
        });
      }
    });
  }

  function showSub(anchor, src) {
    hideSub();
    const list = typeof src.sub === 'function' ? src.sub() : src.sub;
    const sub = document.createElement('div');
    sub.className = 'popup show sub-panel';
    sub.innerHTML = renderItems(list);
    document.body.appendChild(sub);
    const r = anchor.getBoundingClientRect();
    const w = sub.offsetWidth || 210;
    sub.style.left = Math.max(4, Math.min(r.right - 2, window.innerWidth - w - 8)) + 'px';
    const h = sub.offsetHeight;
    sub.style.top = Math.max(4, Math.min(r.top - 4, window.innerHeight - h - 8)) + 'px';
    const nodes = sub.querySelectorAll('.mi');
    let k = 0;
    for (const it of list) {
      if (it.sep) continue;
      const el = nodes[k++];
      if (!el) break;
      el.addEventListener('click', () => {
        if (it.disabled) return;
        closeMenu();
        if (it.cmd) Z.run(it.cmd);
        else if (it.run) it.run();
      });
    }
  }

  function hideSub() {
    document.querySelectorAll('.sub-panel').forEach((n) => n.remove());
  }

  function closeMenu() {
    popup.className = 'popup';
    popup.innerHTML = '';
    hideSub();
    openIdx = -1;
    document.querySelectorAll('.menu-root').forEach((b) => b.classList.remove('open'));
  }
  Z.closeMenu = closeMenu;

  /* ---------------- 命令面板 ---------------- */
  let palItems = [];
  let palSel = 0;

  function palBuild(q) {
    const all = [];
    for (const c of Z.cmdList) all.push({ title: c.title, key: c.key, icon: c.icon, id: c.id });
    for (const t of Z.targets || []) all.push({ title: '转换目标：' + t.title, key: '', icon: 'i-cpu', id: t.id });
    const ql = String(q || '').toLowerCase().trim();
    let list = all;
    if (ql) {
      list = all.filter((x) => (x.title + ' ' + (x.id || '')).toLowerCase().indexOf(ql) >= 0);
      // 首字母/拼音无关的简单加权：前缀命中优先
      list.sort((a, b) => {
        const ap = a.title.toLowerCase().indexOf(ql) === 0 ? 0 : 1;
        const bp = b.title.toLowerCase().indexOf(ql) === 0 ? 0 : 1;
        return ap - bp;
      });
    }
    return list.slice(0, 60);
  }

  function palRender(q) {
    palItems = palBuild(q);
    palSel = 0;
    const box = $('paletteList');
    if (!palItems.length) {
      box.innerHTML = '<div class="palette-item"><span class="lbl">没有匹配的命令</span></div>';
      return;
    }
    let buf = '';
    for (let i = 0; i < palItems.length; i++) {
      const it = palItems[i];
      buf +=
        '<div class="palette-item' + (i === palSel ? ' sel' : '') + '" data-i="' + i + '">' +
        (it.icon ? svg(it.icon) : '') +
        '<span class="lbl">' + html(it.title) + '</span>' +
        (it.key ? '<span class="sc">' + html(it.key) + '</span>' : '') +
        '</div>';
    }
    box.innerHTML = buf;
  }

  Z.openPalette = function () {
    const mask = $('paletteMask');
    mask.classList.add('show');
    const inp = $('paletteInput');
    inp.value = '>';
    palRender('');
    setTimeout(() => { inp.focus(); inp.setSelectionRange(1, 1); }, 0);
  };

  function palClose() { $('paletteMask').classList.remove('show'); }
  Z.palClose = palClose;

  function palRun(i) {
    const it = palItems[i];
    if (!it) return;
    palClose();
    if (it.id && (it.id.indexOf('target.') === 0)) Z.run(it.id);
    else if (it.id) Z.run(it.id);
  }

  /* ---------------- 交互绑定（菜单 / 面板 / 命令面板） ---------------- */
  function bindUI() {
    renderMenubar();
    $('menubar').addEventListener('click', (e) => {
      const b = e.target.closest('.menu-root');
      if (!b) return;
      const i = parseInt(b.dataset.menu, 10);
      if (openIdx === i) closeMenu();
      else openMenu(i);
      e.stopPropagation();
    });
    $('menubar').addEventListener('mouseover', (e) => {
      const b = e.target.closest('.menu-root');
      if (!b || openIdx < 0) return;
      const i = parseInt(b.dataset.menu, 10);
      if (i !== openIdx) openMenu(i);
    });

    document.addEventListener('click', (e) => {
      if (e.target.closest('#popup') || e.target.closest('.sub-panel')) return;
      if (e.target.closest('.menu-root')) return;
      closeMenu();
    });

    $('activitybar').addEventListener('click', (e) => {
      const b = e.target.closest('.act-btn');
      if (!b) return;
      if (b.id === 'btnHelp') { Z.showManual(); return; }
      const p = b.dataset.panel;
      if (!p) return;
      // Ctrl+B 统一为「显示/隐藏侧边栏」（VS Code 习惯），切面板本身不再占键。
      if (S.panel === p && !$('body').classList.contains('side-hidden')) {
        $('body').classList.add('side-hidden');
        document.querySelectorAll('.act-btn').forEach((x) => x.classList.remove('active'));
        return;
      }
      Z.showPanel(p);
    });

    // 命令面板
    const pm = $('paletteMask');
    pm.addEventListener('click', (e) => { if (e.target === pm) palClose(); });
    const pi = $('paletteInput');
    pi.addEventListener('input', () => {
      let v = pi.value;
      if (v.charAt(0) !== '>') { v = '>' + v.replace(/^>+/, ''); pi.value = v; }
      palRender(v.slice(1));
    });
    pi.addEventListener('keydown', (e) => {
      const n = palItems.length;
      if (e.key === 'ArrowDown') { e.preventDefault(); if (n) { palSel = (palSel + 1) % n; palRefreshSel(); } }
      else if (e.key === 'ArrowUp') { e.preventDefault(); if (n) { palSel = (palSel - 1 + n) % n; palRefreshSel(); } }
      else if (e.key === 'Enter') { e.preventDefault(); palRun(palSel); }
      else if (e.key === 'Escape') { e.preventDefault(); palClose(); }
    });
    $('paletteList').addEventListener('click', (e) => {
      const it = e.target.closest('.palette-item');
      if (!it) return;
      palRun(parseInt(it.dataset.i, 10));
    });
  }

  function palRefreshSel() {
    const nodes = $('paletteList').querySelectorAll('.palette-item');
    nodes.forEach((n, i) => n.classList.toggle('sel', i === palSel));
    if (nodes[palSel] && nodes[palSel].scrollIntoView) {
      nodes[palSel].scrollIntoView({ block: 'nearest' });
    }
  }

  /* ============================================================
     界面层 B：模态文件选择器 / 官方示例
     ============================================================ */
  let mMode = 'open';
  let mDir = '';
  let mSel = '';
  let mCb = null;

  function baseName(p) { return String(p || '').split(/[\\/]/).pop(); }
  function joinPath(a, b) { return String(a || '').replace(/[\\/]+$/, '') + '\\' + b; }
  function parentOf(p) {
    const s = String(p || '').replace(/[\\/]+$/, '');
    const i = Math.max(s.lastIndexOf('\\'), s.lastIndexOf('/'));
    return i > 0 ? s.slice(0, i) : '';
  }
  Z.baseName = baseName;
  Z.joinPath = joinPath;

  function projectDir() {
    if (S.engine && S.engine.zhc) return parentOf(S.engine.zhc);
    return S.rootDir || '';
  }
  function sampleDir() { return joinPath(projectDir(), '示例'); }
  Z.sampleDir = sampleDir;

  Z.openModal = function (mode, cb) {
    mMode = mode || 'open';
    mSel = '';
    mCb = cb || null;
    if (!mDir) mDir = projectDir();
    if (mDir && mMode === 'open' && S.curDir) mDir = S.curDir;
    $('modalMask').classList.add('show');
    $('modalTitle').textContent = mMode === 'saveAs' ? '另存为' : mMode === 'dir' ? '选择目录' : '打开文件';
    $('modalFoot').style.display = mMode === 'open' ? 'none' : 'flex';
    const t = Z.activeTab();
    $('modalNameInput').value = mMode === 'saveAs' ? (t ? t.name : 'main.zc') : '';
    modalGo(mDir);
    setTimeout(() => { if (mMode !== 'open') { const n = $('modalNameInput'); n.focus(); n.select(); } }, 20);
  };

  function modalClose() { $('modalMask').classList.remove('show'); }

  async function modalGo(dir) {
    const box = $('modalList');
    box.innerHTML = '<div class="m-empty">读取目录中…</div>';
    let r;
    try {
      r = await Z.call('zhc_fs_list', { dir: dir || null });
    } catch (e) {
      box.innerHTML = '<div class="m-empty">' + html(Z.fmtErr(e)) + '</div>';
      return;
    }
    mDir = r.dir || dir || '';
    $('modalPath').textContent = mDir;
    $('modalPath').title = mDir;
    let buf = '';
    const dirs = r.dirs || [];
    const files = r.files || [];
    for (const d of dirs) {
      buf += '<div class="m-item dir" data-t="d" data-v="' + html(d) + '">' + svg('i-folder') +
        '<span class="nm">' + html(d) + '</span></div>';
    }
    for (const f of files) {
      if (mMode === 'dir') continue;
      buf += '<div class="m-item" data-t="f" data-v="' + html(f.name) + '">' + svg('i-code') +
        '<span class="nm">' + html(f.name) + '</span><span class="sz">' + Z.fmtSize(f.size) + '</span></div>';
    }
    if (!buf) buf = '<div class="m-empty">' + (mMode === 'dir' ? '该目录下没有子目录' : '该目录下没有 ZHC 源文件（.zc / .zhc / .txt）') + '</div>';
    box.innerHTML = buf;
  }

  function bindModal() {
    $('modalClose').addEventListener('click', modalClose);
    $('modalMask').addEventListener('click', (e) => { if (e.target === $('modalMask')) modalClose(); });
    $('modalUp').addEventListener('click', () => {
      const up = parentOf(mDir);
      if (!up || up === mDir) { modalGo(''); return; }
      modalGo(up);
    });
    $('modalList').addEventListener('click', (e) => {
      const it = e.target.closest('.m-item');
      if (!it) return;
      $('modalList').querySelectorAll('.m-item').forEach((n) => n.classList.remove('sel'));
      it.classList.add('sel');
      mSel = it.dataset.v;
      if (it.dataset.t === 'd') {
        modalGo(joinPath(mDir, mSel));
        mSel = '';
        return;
      }
      if (mMode === 'saveAs') $('modalNameInput').value = mSel;
    });
    $('modalList').addEventListener('dblclick', (e) => {
      const it = e.target.closest('.m-item');
      if (!it || it.dataset.t !== 'f') return;
      modalClose();
      const p = joinPath(mDir, it.dataset.v);
      Z.openPath(p).catch((err) => Z.toast(Z.fmtErr(err), 'err'));
    });
    $('modalConfirm').addEventListener('click', () => { modalOk().catch((e) => Z.toast(Z.fmtErr(e), 'err')); });
    $('modalNameInput').addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); modalOk().catch((err) => Z.toast(Z.fmtErr(err), 'err')); }
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && $('modalMask').classList.contains('show')) { e.preventDefault(); modalClose(); }
    });
  }

  async function modalOk() {
    if (mMode === 'dir') {
      const d = mDir;
      const cb = mCb;
      modalClose();
      if (cb) cb(d);
      return;
    }
    let nm = String($('modalNameInput').value || '').trim();
    if (!nm) { Z.toast('请输入文件名', 'warn'); return; }
    if (!/\.(zc|zhc|txt)$/i.test(nm)) nm += '.zc';
    const full = joinPath(mDir, nm);
    const t = Z.activeTab();
    if (!t) { modalClose(); Z.toast('没有活动标签', 'warn'); return; }
    const r = await Z.call('zhc_fs_write', { path: full, content: t.content });
    const real = (r && r.path) || full;
    t.path = real;
    t.name = baseName(real);
    t.saved = t.content;
    Z.pushRecent(real);
    modalClose();
    Z.activate(t.id);
    if (S.rootDir) Z.reloadTree().catch(() => {});
    Z.toast('已另存为 ' + t.name, 'ok');
  }

  /* ---------------- 官方示例 ---------------- */
  Z.samples = [];
  Z.loadSamples = async function () {
    try {
      const r = await Z.call('zhc_fs_list', { dir: sampleDir() });
      Z.samples = (r.files || []).map((f) => f.name).filter((n) => /\.zc$/i.test(n));
    } catch (_) { Z.samples = []; }
    return Z.samples;
  };
  Z.openSample = async function () {
    const list = await Z.loadSamples();
    if (!list.length) { Z.toast('未找到示例目录：' + sampleDir(), 'warn'); return; }
    Z.openModal('open');
    setTimeout(() => { modalGo(sampleDir()); }, 0);
  };
  Z.openSampleFile = function (name) {
    return Z.openPath(joinPath(sampleDir(), name)).catch((e) => Z.toast(Z.fmtErr(e), 'err'));
  };

  /* ============================================================
     界面层 C：帮助 / 信息覆盖层
     ============================================================ */
  let sheetMask = null;

  function ensureSheet() {
    if (sheetMask) return sheetMask;
    sheetMask = document.createElement('div');
    sheetMask.className = 'sheet-mask';
    sheetMask.innerHTML =
      '<div class="sheet"><div class="sheet-head">' +
      '<h3 id="sheetTitle">手册</h3>' +
      '<button class="icon-btn" id="sheetClose">' + svg('i-x') + '</button>' +
      '</div><div class="sheet-body" id="sheetBody"></div></div>';
    document.body.appendChild(sheetMask);
    sheetMask.addEventListener('click', (e) => {
      if (e.target === sheetMask || e.target.closest('#sheetClose')) Z.sheetClose();
    });
    return sheetMask;
  }

  Z.sheet = function (title, body) {
    const m = ensureSheet();
    m.querySelector('#sheetTitle').textContent = title;
    m.querySelector('#sheetBody').innerHTML = body;
    m.classList.add('show');
    m.querySelector('.sheet-body').scrollTop = 0;
  };
  Z.sheetClose = function () { if (sheetMask) sheetMask.classList.remove('show'); };

  function tbl(head, rows) {
    let buf = '<table><thead><tr>';
    for (const h of head) buf += '<th>' + html(h) + '</th>';
    buf += '</tr></thead><tbody>';
    for (const r of rows) {
      buf += '<tr>';
      for (let i = 0; i < r.length; i++) {
        buf += '<td class="' + (i === 0 ? 'k' : i === r.length - 1 ? 'mute' : '') + '">' + html(r[i]) + '</td>';
      }
      buf += '</tr>';
    }
    return buf + '</tbody></table>';
  }

  Z.showManual = function () {
    const body =
      '<h4>程序骨架</h4>' +
      '<pre style="margin:0;line-height:1.9"><code>定义 甲 为 整数 17' +
      '\n循环 序 从 1 到 10 步 1' +
      '\n    输出 序' +
      '\n结束' +
      '\n函数 加(甲:整数, 乙:整数) 返回 整数' +
      '\n    返回 甲 + 乙' +
      '\n结束</code></pre>' +
      '<h4>语句要点</h4>' +
      '<table><tbody>' +
      '<tr><td class="k">定义 名 为 类型 初值</td><td>声明变量，类型取 整数 / 浮点 / 文本 / 逻辑 / 字节 / 指针 / 表 / 记录 / 列表 / 任意值</td></tr>' +
      '<tr><td class="k">设 名 为 表达式</td><td>赋值</td></tr>' +
      '<tr><td class="k">如果 条件 则 … 否则如果 … 否则 … 结束</td><td>分支；条件可用 且 / 或 / 非 组合</td></tr>' +
      '<tr><td class="k">当 条件 循环 … 结束</td><td>条件循环</td></tr>' +
      '<tr><td class="k">循环 序 从 a 到 b 步 s … 结束</td><td>计数循环</td></tr>' +
      '<tr><td class="k">函数 名(参:类型) 返回 类型 … 结束</td><td>函数定义；调用即 名(实参)</td></tr>' +
      '<tr><td class="k">外部 函数 名() 返回 类型</td><td>声明外部符号（如 Win32 API）</td></tr>' +
      '<tr><td class="k">输出 表达式</td><td>标准输出</td></tr>' +
      '<tr><td class="k">输入</td><td>标准输入（表达式，返回文本）</td></tr>' +
      '</tbody></table>' +
      '<h4>三目标产物</h4>' +
      '<table><tbody>' +
      '<tr><td class="k">x86-64</td><td>原生 PE32+ 可执行文件 .exe，可直接双击运行</td></tr>' +
      '<tr><td class="k">wasm32-wasi</td><td>静态 WASI 模块 .wasm，无外部依赖，可被 wasmtime 等运行时加载</td></tr>' +
      '<tr><td class="k">wasm32-unknown-unknown</td><td>零 import 纯计算模块 .wasm，可嵌入浏览器 / 宿主，不含系统调用类内置</td></tr>' +
      '</tbody></table>' +
      '<h4>常用流程</h4>' +
      '<div>写代码 → <code>Ctrl+Shift+B</code> 语法诊断 → <code>Ctrl+Enter</code> 编译运行 → ' +
      '<code>Ctrl+Shift+T</code> 打开转换中心选目标 → 开始转换 → 打开产物所在目录。</div>';
    Z.sheet('ZHC 语言手册', body);
  };

  Z.showBuiltins = function () {
    const L = Z.lang || {};
    const list = L.builtins || [];
    const rows = list.map((b) => {
      const sig = b.signature || (b.name + '(' + (b.min === b.max ? b.min : b.min + '~' + b.max) + ')');
      const tail = (b.noos ? '（wasm32-unknown-unknown 下不可用）' : '') + (b.desc || '');
      return [sig, '', tail];
    });
    Z.sheet('内置函数表（' + list.length + ' 个）',
      (list.length ? tbl(['签名', '', '说明'], rows) : '<div class="m-empty">未读取到内置函数表</div>') +
      '<h4>说明</h4><div>wasm32-unknown-unknown 目标为零 import 纯计算模块，涉及系统调用的内置函数在该目标下不可用，' +
      '编译前请切到 x86-64 或 wasm32-wasi。</div>');
  };

  Z.showErrors = function () {
    const L = Z.lang || {};
    const list = L.errors || [];
    const rows = list.map((e) => [e.code || '', e.name || '', e.src || '']);
    Z.sheet('错误码表（' + list.length + ' 项）',
      (list.length ? tbl(['错误码', '含义', '典型出处'], rows) : '<div class="m-empty">未读取到错误码表</div>') +
      '<h4>回显机制</h4><div>编译失败时内核把 <code>文件名:行:列</code> 与中文错误码写入 stderr，' +
      '壳层解析后写入「问题」面板，点击条目直接定位到出错行。</div>');
  };

  Z.showKeys = function () {
    const items = Z.cmdList.filter((c) => c.key);
    const rows = items.map((c) => [c.title, c.key, '命令']);
    const extra = [
      ['命令面板', 'Ctrl+Shift+P', '内置'],
      ['保存并运行', 'Ctrl+S 后 Ctrl+Enter', '内置'],
      ['关闭弹层 / 菜单', 'Esc', '内置']
    ];
    const all = rows.concat(extra);
    Z.sheet('快捷键一览（' + all.length + ' 项）',
      '<div>键位由命令注册表与内置通道直接生成，改 <code>reg(id, title, key)</code> 即同步生效。</div>' +
      tbl(['命令', '快捷键', '来源'], all));
  };

  Z.showAbout = async function () {
    let ver = '未探测';
    let zhcPath = '—';
    let pyPath = '—';
    if (S.engine && S.engine.ok) {
      ver = S.engine.version || '—';
      zhcPath = S.engine.zhc || '—';
      pyPath = S.engine.python || '—';
    }
    const body =
      '<h4>ZHC Studio 2.0</h4>' +
      '<div>老孟中文编程 · 桌面壳（Tauri 2 + 原生 HTML/CSS/JS），只做编辑、编译运行与中文报错回显，' +
      '语言能力全部由内核 <code>zhc.py</code> 承担。</div>' +
      '<h4>运行环境</h4>' +
      tbl(['项', '', '值'], [
        ['内核版本', '', ver],
        ['内核路径', '', zhcPath],
        ['Python', '', pyPath],
        ['工作区', '', S.rootDir || '—'],
        ['后端桥', '', Z.hasBackend ? '已连接' : '未连接（浏览器预览模式）']
      ]) +
      '<h4>调用链</h4>' +
      '<div>壳命令 → <code>python -X utf8 zhc.py 源文件 参数</code> → 独立临时工作目录 → 产物回写源文件目录 → 输出与中文错误回传界面。</div>';
    Z.sheet('关于 ZHC Studio', body);
  };

  Z.showApi = async function () {
    const t = Z.activeTab();
    Z.sheet('内核 API 清单', '<div class="m-empty">正在读取内核 API…</div>');
    try {
      const r = await Z.call('zhc_call', { source: t ? t.content : '', flag: '--api' });
      const txt = (r.stdout || '') + (r.stderr || '');
      Z.sheet('内核 API 清单',
        '<pre style="margin:0;font-family:var(--font-code);font-size:11.5px;white-space:pre-wrap;color:var(--fg-dim)">' +
        html(txt || '（内核未返回内容）') + '</pre>');
    } catch (e) {
      Z.sheet('内核 API 清单', '<div class="m-empty">' + html(Z.fmtErr(e)) + '</div>');
    }
  };

  Z.showVersion = async function () {
    Z.sheet('内核版本信息', '<div class="m-empty">正在探测内核…</div>');
    try {
      const v = await Z.call('zhc_version');
      const tg = (v.targets || []).join(' / ') || '—';
      Z.sheet('内核版本信息',
        tbl(['项', '', '值'], [
          ['状态', '', v.ok ? '可用' : '异常'],
          ['版本', '', v.version || '—'],
          ['内核路径', '', v.zhc || '—'],
          ['Python', '', v.python || '—'],
          ['支持目标', '', tg]
        ]));
    } catch (e) {
      Z.sheet('内核版本信息', '<div class="m-empty">' + html(Z.fmtErr(e)) + '</div>');
    }
  };

  /* ============================================================
     界面层 D：工具栏 / 标签栏 / 转换中心
     ============================================================ */
  Z.targets = [
    { id: 'target.x86', key: 'x86-64', title: 'x86-64 原生', desc: 'PE32+ 可执行文件（.exe），双击直接运行', icon: 'i-cpu' },
    { id: 'target.wasi', key: 'wasm32-wasi', title: 'wasm32-wasi', desc: '静态 WASI 模块（.wasm），无外部依赖', icon: 'i-box' },
    { id: 'target.unknown', key: 'wasm32-unknown-unknown', title: 'wasm32-unknown-unknown', desc: '零 import 纯计算模块（.wasm），可嵌入宿主', icon: 'i-zap' }
  ];

  function targetByKey(k) {
    for (const t of Z.targets) if (t.key === k) return t;
    return Z.targets[0];
  }

  Z.setTarget = function (k) {
    const t = targetByKey(k);
    S.target = t.key;
    try { localStorage.setItem('zhc.target', t.key); } catch (_) {}
    renderTargets();
    const name = $('sbTargetName');
    if (name) name.textContent = t.title;
    const sb = $('sbTarget');
    if (sb) sb.title = t.title + ' · ' + t.desc;
    Z.toast('转换目标：' + t.title, 'info');
  };

  function renderTargets() {
    const box = $('targetGrid');
    if (!box) return;
    let buf = '';
    for (const t of Z.targets) {
      const on = t.key === S.target;
      buf += '<div class="target-card' + (on ? ' on' : '') + '" data-target="' + t.key + '">' +
        '<span class="t-dot' + (on ? ' on' : '') + '"></span>' +
        '<div class="t-body">' +
        '<div class="t-name">' + svg(t.icon + '', 't-ico') + html(t.title) +
        (on ? '<span class="tag">当前</span>' : '') + '</div>' +
        '<div class="t-desc">' + html(t.desc) + '</div>' +
        '</div>' +
        '</div>';
    }
    box.innerHTML = buf;
    box.querySelectorAll('.target-card').forEach((el) => {
      el.addEventListener('click', () => Z.setTarget(el.dataset.target));
    });
    const name = $('sbTargetName');
    if (name) name.textContent = targetByKey(S.target).title;
  }
  Z.renderTargets = renderTargets;

  /* ---------------- 产物列表 ---------------- */
  function artRow(a) {
    return '<div class="m-item" data-art="' + html(a.artifact || '') + '" title="' + html(a.artifact || '') + '">' +
      svg('i-box') +
      '<span class="nm">' + html(a.name || Z.baseName(a.artifact)) + '</span>' +
      '<span class="sz">' + Z.fmtSize(a.bytes) + '</span></div>';
  }

  Z.renderArtifacts = function () {
    const list = S.artifacts || [];
    const empty = '<div class="m-empty">本次会话还没有产物</div>';
    for (const id of ['artifactList2', 'artifactListDock']) {
      const el = $(id);
      if (!el) continue;
      el.innerHTML = list.length ? list.map(artRow).join('') : empty;
      el.querySelectorAll('.m-item').forEach((row) => {
        row.addEventListener('dblclick', () => Z.revealPath(row.dataset.art));
      });
    }
    const c = $('artCount');
    if (c) c.textContent = list.length ? String(list.length) : '';
  };

  Z.revealPath = function (p) {
    if (!p) { Z.toast('没有可打开的路径', 'warn'); return; }
    Z.call('zhc_reveal', { path: p }).catch((e) => Z.toast(Z.fmtErr(e), 'err'));
  };

  Z.revealLast = function () {
    const list = S.artifacts || [];
    if (!list.length) { Z.toast('本次会话还没有产物，先执行一次转换', 'warn'); return; }
    Z.revealPath(list[list.length - 1].artifact);
  };

  /* ---------------- 转换 ---------------- */
  Z.doBuild = async function () {
    const t = Z.activeTab();
    if (!t) { Z.toast('先新建或打开一个源文件', 'warn'); return; }
    if (S.busy) { Z.toast('正在执行，请稍候', 'warn'); return; }
    const target = S.target;
    const outName = String($('convName').value || '').trim();
    const outDir = String($('convDir').value || '').trim();
    const res = $('convResult');

    Z.busy(true);
    Z.setDock('output');
    Z.outHead('转换 · ' + t.name + ' → ' + targetByKey(target).title, null, true);
    res.className = 'conv-result show';
    res.innerHTML = '<div class="r-head"><span class="spin"></span> 正在转换…</div>';
    const t0 = Date.now();
    try {
      const r = await Z.call('zhc_build', {
        source: t.content,
        target: target,
        out_dir: outDir || null,
        out_name: outName || null,
        outDir: outDir || null,
        outName: outName || null
      });
      const ms = Date.now() - t0;
      if (r && r.ok) {
        const art = {
          target: r.target || target,
          artifact: r.artifact || '',
          name: r.name || Z.baseName(r.artifact),
          bytes: r.bytes || 0,
          sha256: r.sha256 || '',
          ms: ms
        };
        S.artifacts.push(art);
        S.lastRun = { ok: true, ms: ms, target: art.target };
        Z.renderArtifacts();
        res.className = 'conv-result show ok';
        res.innerHTML =
          '<div class="r-head">' + svg('i-check') + ' 转换成功 · ' + Math.round(ms) + ' ms</div>' +
          '<div class="r-row"><b>目标</b><span>' + html(targetByKey(art.target).title) + '</span></div>' +
          '<div class="r-row"><b>产物</b><span class="r-val">' + html(art.name || '') + '</span></div>' +
          '<div class="r-row"><b>大小</b><span>' + Z.fmtSize(art.bytes) + '</span></div>' +
          '<div class="r-row"><b>路径</b><span class="r-val">' + html(art.artifact) + '</span></div>' +
          (art.sha256 ? '<div class="r-row"><b>SHA256</b><span class="r-val">' + html(art.sha256) + '</span></div>' : '') +
          '<button class="pill-btn primary" id="btnRevealInline" style="margin-top:10px;justify-content:center">' +
          svg('i-external') + ' 打开产物所在目录</button>';
        const rb = $('btnRevealInline');
        if (rb) rb.addEventListener('click', () => Z.revealPath(art.artifact));
        Z.out('产物：' + art.artifact, 'ln-ok');
        Z.out('大小：' + Z.fmtSize(art.bytes) + ' · 用时 ' + Math.round(ms) + ' ms', 'ln-dim');
        if (r.stdout) r.stdout.split(/\r?\n/).forEach((l) => { if (l) Z.out(l, 'ln'); });
        res.scrollIntoView({ block: 'nearest' });
      } else {
        S.lastRun = { ok: false, ms: ms, target: target };
        const errTxt = (r && (r.stderr || r.stdout)) || '（内核无输出）';
        Z.setProblems(Z.parseProblems(errTxt));
        res.className = 'conv-result show bad';
        res.innerHTML = '<div class="r-head">' + svg('i-warn') + ' 转换失败</div>' +
          '<div class="r-row"><b>退出码</b><span>' + html(String((r && r.code) == null ? '—' : r.code)) + '</span></div>';
        Z.outHead('转换失败', 'ln-err', true);
        errTxt.split(/\r?\n/).forEach((l) => { if (l) Z.out(l, 'ln-err'); });
        Z.setDock('problems');
      }
    } catch (e) {
      res.className = 'conv-result show bad';
      res.innerHTML = '<div class="r-head">' + svg('i-warn') + ' 转换失败</div>';
      Z.out(e && e.message ? String(e.message) : Z.fmtErr(e), 'ln-err');
      Z.toast(Z.fmtErr(e), 'err');
    } finally {
      Z.busy(false);
      Z.updateStatus();
    }
  };

  /* ---------------- 运行 / 诊断 ---------------- */
  Z.doRun = async function () {
    const t = Z.activeTab();
    if (!t) { Z.toast('先新建或打开一个源文件', 'warn'); return; }
    if (S.busy) { Z.toast('正在执行，请稍候', 'warn'); return; }
    Z.busy(true);
    Z.setDock('output');
    Z.outClear();
    Z.outHead('编译并运行 · ' + t.name, null, true);
    const t0 = Date.now();
    try {
      const r = await Z.call('zhc_call', { source: t.content, flag: '--run' });
      const ms = Date.now() - t0;
      S.lastRun = { ok: !!(r && r.ok), ms: ms, target: S.target };
      if (r && r.stdout) r.stdout.split(/\r?\n/).forEach((l) => { if (l) Z.out(l, 'ln'); });
      if (r && r.stderr) {
        const probs = Z.parseProblems(r.stderr);
        if (probs.length) {
          Z.setProblems(probs);
          r.stderr.split(/\r?\n/).forEach((l) => { if (l) Z.out(l, 'ln-err'); });
          Z.setDock('problems');
          Z.outHead('运行结束（有错误）· ' + Math.round(ms) + ' ms', 'ln-err', true);
        } else {
          r.stderr.split(/\r?\n/).forEach((l) => { if (l) Z.out(l, 'ln-err'); });
          Z.outHead('运行结束 · 退出码 ' + (r.code == null ? '—' : r.code) + ' · ' + Math.round(ms) + ' ms', r.ok ? 'ln-ok' : 'ln-err', true);
        }
      } else {
        if (!(r && r.stdout)) Z.out('（程序没有输出）', 'ln-dim');
        Z.outHead('运行结束 · 退出码 ' + ((r && r.code) == null ? '0' : r.code) + ' · ' + Math.round(ms) + ' ms', r && r.ok ? 'ln-ok' : 'ln-err', true);
      }
      if (r && r.ok) Z.setProblems([]);
    } catch (e) {
      Z.out('运行失败：' + (e && e.message ? e.message : Z.fmtErr(e)), 'ln-err');
      Z.toast(Z.fmtErr(e), 'err');
    } finally {
      Z.busy(false);
      Z.updateStatus();
    }
  };

  Z.doCheck = async function () {
    const t = Z.activeTab();
    if (!t) { Z.toast('先新建或打开一个源文件', 'warn'); return; }
    if (S.busy) { Z.toast('正在执行，请稍候', 'warn'); return; }
    Z.busy(true);
    Z.setDock('output');
    Z.outClear();
    Z.outHead('语法诊断 · ' + t.name, null, true);
    try {
      const r = await Z.call('zhc_call', { source: t.content, flag: '--诊断' });
      const txt = ((r && r.stdout) || '') + '\n' + ((r && r.stderr) || '');
      const probs = Z.parseProblems(txt);
      Z.setProblems(probs);
      if (probs.length) {
        Z.outHead('发现 ' + probs.length + ' 个问题', 'ln-err', true);
        txt.split(/\r?\n/).forEach((l) => { if (l.trim()) Z.out(l, 'ln-err'); });
        Z.setDock('problems');
        Z.toast('发现 ' + probs.length + ' 个问题', 'warn');
      } else {
        Z.outHead('语法诊断通过，未发现问题', 'ln-ok', true);
        if ((r && r.stdout || '').trim()) (r.stdout || '').split(/\r?\n/).forEach((l) => { if (l) Z.out(l, 'ln'); });
        Z.toast('语法诊断通过', 'ok');
      }
    } catch (e) {
      Z.out('诊断失败：' + (e && e.message ? e.message : Z.fmtErr(e)), 'ln-err');
      Z.toast(Z.fmtErr(e), 'err');
    } finally {
      Z.busy(false);
      Z.updateStatus();
    }
  };

  Z.copyOut = function () {
    const txt = $('out').textContent || '';
    if (!txt.trim()) { Z.toast('输出为空', 'warn'); return; }
    if (navigator.clipboard) {
      navigator.clipboard.writeText(txt).then(() => Z.toast('输出已复制', 'ok')).catch(() => Z.toast('复制失败', 'err'));
    } else { Z.toast('当前环境不支持剪贴板', 'warn'); }
  };

  Z.indentAll = function () {
    const t = Z.activeTab();
    if (!t) return;
    const code = $('code');
    let depth = 0;
    const outLines = code.value.split(/\r?\n/).map((raw) => {
      const s = raw.trim();
      if (!s) return '';
      if (/^结束/.test(s)) depth = Math.max(0, depth - 1);
      const line = '    '.repeat(depth) + s;
      if (/^(如果|当|循环|函数|遍历)/.test(s) && !/结束\s*$/.test(s)) depth += 1;
      return line;
    });
    code.value = outLines.join('\n');
    code.dispatchEvent(new Event('input'));
    Z.toast('已整理缩进', 'ok');
  };

  Z.zoomFont = function (delta) {
    const MIN = 10, MAX = 26;
    if (delta === 0) S.fontSize = 13;
    else S.fontSize = Math.max(MIN, Math.min(MAX, S.fontSize + delta));
    try { localStorage.setItem('zhc.fontSize', String(S.fontSize)); } catch (_) {}
    Z.applyFont();
    Z.toast('字号 ' + S.fontSize + ' px', 'info');
  };

  /* ---------------- 工具栏与空状态 ---------------- */
  function bindToolbar() {
    const on = (id, fn) => { const el = $(id); if (el) el.addEventListener('click', fn); };

    on('btnNewFile', () => Z.run('file.new'));
    on('btnOpenTab', () => Z.run('file.open'));
    on('btnSaveTab', () => Z.run('file.save'));
    on('btnNewTab', () => Z.run('file.new'));
    on('btnRunTop', () => Z.run('run.run'));
    on('btnCheckTop', () => Z.run('run.check'));
    on('btnClearOut', () => Z.run('run.clear'));
    on('btnCopyOut', () => Z.run('run.copy'));
    on('btnToggleDock', () => Z.toggleDock());
    on('btnTheme', () => Z.run('view.theme'));
    on('btnHelp', () => Z.showManual());
    on('btnRefreshTree', () => { Z.reloadTree().then(() => Z.toast('文件树已刷新', 'ok')).catch((e) => Z.toast(Z.fmtErr(e), 'err')); });
    on('btnOpenFolder', () => {
      Z.openModal('dir', (d) => {
        Z.loadRoot(d).then(() => Z.toast('工作区：' + d, 'ok')).catch((e) => Z.toast(Z.fmtErr(e), 'err'));
      });
    });
    on('btnClearProb', () => { Z.setProblems([]); Z.toast('问题已清空', 'info'); });
    on('btnPickConvDir', () => {
      Z.openModal('dir', (d) => { $('convDir').value = d; });
    });
    on('btnBuild', () => Z.doBuild());

    // 欢迎页快捷入口
    on('emptyNewFile', () => Z.run('file.new'));
    on('emptyOpenFile', () => Z.run('file.open'));
    on('emptySample', () => Z.run('file.sample'));

    // 标签栏委托
    const tabs = $('tabs');
    if (tabs) {
      tabs.addEventListener('click', (e) => {
        const cl = e.target.closest('[data-close]');
        if (cl) { e.stopPropagation(); Z.closeTab(parseInt(cl.dataset.close, 10)); return; }
        const tab = e.target.closest('[data-id]');
        if (tab) Z.activate(parseInt(tab.dataset.id, 10));
      });
      tabs.addEventListener('mousedown', (e) => {
        if (e.button === 1) {
          const tab = e.target.closest('[data-id]');
          if (tab) { e.preventDefault(); Z.closeTab(parseInt(tab.dataset.id, 10)); }
        }
      });
    }

    // 底部面板切换
    document.querySelectorAll('.dock-tab').forEach((b) => {
      b.addEventListener('click', () => Z.setDock(b.dataset.dock));
    });

    // 全局查找
    const gs = $('gSearchGo');
    if (gs) gs.addEventListener('click', () => gSearch(false));
    const gi = $('gSearchInput');
    if (gi) gi.addEventListener('keydown', (e) => { if (e.key === 'Enter') gSearch(false); });

    Z.renderArtifacts();
  }

  async function gSearch() {
    const q = String($('gSearchInput').value || '').trim();
    const box = $('gSearchResult');
    if (!q) { box.innerHTML = '<div class="m-empty">输入关键词后按 Enter</div>'; return; }
    if (!S.rootDir) { box.innerHTML = '<div class="m-empty">未确定工作区目录</div>'; return; }
    box.innerHTML = '<div class="m-empty">搜索中…</div>';
    const hits = [];
    const skip = new Set(['target', 'build', '.git', 'node_modules', '.cargo', '__pycache__']);
    async function walk(dir, depth) {
      if (depth > 4 || hits.length >= 200) return;
      let r;
      try { r = await Z.call('zhc_fs_list', { dir: dir }); } catch (_) { return; }
      for (const f of r.files || []) {
        if (hits.length >= 200) return;
        if (!/\.(zc|zhc)$/i.test(f.name)) continue;
        try {
          const fr = await Z.call('zhc_fs_read', { path: Z.joinPath(r.dir, f.name) });
          const lines = String(fr.content || '').split(/\r?\n/);
          for (let i = 0; i < lines.length; i++) {
            if (lines[i].indexOf(q) >= 0) {
              hits.push({ path: fr.path, name: fr.name, line: i + 1, text: lines[i].trim().slice(0, 160) });
              if (hits.length >= 200) break;
            }
          }
        } catch (_) {}
      }
      for (const d of r.dirs || []) {
        if (skip.has(String(d).toLowerCase())) continue;
        await walk(Z.joinPath(r.dir, d), depth + 1);
      }
    }
    await walk(S.rootDir, 0);
    if (!hits.length) { box.innerHTML = '<div class="m-empty">没有匹配「' + html(q) + '」的内容</div>'; return; }
    let buf = '<div class="m-empty" style="padding:6px 8px;text-align:left">' + hits.length + ' 处匹配</div>';
    for (const h of hits) {
      buf += '<div class="m-item" data-p="' + html(h.path) + '" data-l="' + h.line + '" title="' + html(h.path) + ':' + h.line + '">' +
        svg('i-search') + '<span class="nm">' + html(h.name) + ':' + h.line + ' · ' + html(h.text) + '</span></div>';
    }
    box.innerHTML = buf;
    box.querySelectorAll('.m-item').forEach((el) => {
      el.addEventListener('click', () => {
        Z.openPath(el.dataset.p).then(() => setTimeout(() => Z.gotoLine(parseInt(el.dataset.l, 10)), 60))
          .catch((e) => Z.toast(Z.fmtErr(e), 'err'));
      });
    });
  }

  /* ============================================================
     界面层 E：智能体（本地内核驱动）
     ============================================================ */
  const CHIPS = [
    { t: '诊断当前文件', q: '诊断当前文件' },
    { t: '解释选中代码', q: '解释选中代码' },
    { t: '生成求素数程序', q: '生成一个求素数的程序' },
    { t: '最近一次报错', q: '上次为什么报错' },
    { t: '整理缩进', q: '帮我整理缩进' },
    { t: '导出为表格', q: '把选中的表格导出成 xlsx' },
    { t: '如何转 wasm', q: '怎么转换成 wasm' }
  ];

  function agentLog() { return $('agentLog'); }

  function agentSay(who, text) {
    const box = agentLog();
    if (!box) return;
    const el = document.createElement('div');
    el.className = 'msg ' + (who === 'user' ? 'user' : 'bot');
    el.innerHTML = '<span class="who">' + (who === 'user' ? '你' : '智能体') + '</span><div class="bd">' + html(text) + '</div>';
    box.appendChild(el);
    box.scrollTop = box.scrollHeight;
  }
  Z.agentSay = agentSay;

  function agentClear() {
    const box = agentLog();
    if (box) box.innerHTML = '';
    agentWelcome();
    Z.toast('会话已清空', 'info');
  }
  Z.agentClear = agentClear;

  function agentWelcome() {
    agentSay('bot',
      '我是 ZHC 智能体，直连本机内核（zhc.py）执行诊断、编译运行与转换，不经过网络。\n' +
      '可以让我：诊断当前文件 / 解释选中代码 / 解释错误码 / 从示例生成程序 / 整理缩进 / 说明转换目标 / 把选中内容导出成 xlsx·csv·docx·pdf·html（本机桥写盘）。');
  }

  function selectedText() {
    const c = $('code');
    if (!c) return '';
    const a = c.selectionStart, b = c.selectionEnd;
    return a !== b ? c.value.slice(a, b) : '';
  }

  async function explainCode(src) {
    const L = Z.lang || {};
    const kws = L.keywords || [];
    const fns = L.builtins || [];
    const fnNames = fns.map((f) => f.name);
    const found = new Set();
    for (const k of kws) if (src.indexOf(k) >= 0) found.add('关键字 ' + k);
    for (const f of fnNames) if (new RegExp('(^|[^\\w\\u4e00-\\u9fa5])' + f + '\\s*\\(').test(src)) found.add('内置函数 ' + f);
    const lines = src.split(/\r?\n/).length;
    const chars = src.length;
    let tip = '';
    if (/循环/.test(src)) tip += '· 含计数循环（循环 … 从 … 到 … 步 … 结束）\n';
    if (/当/.test(src)) tip += '· 含条件循环（当 … 循环 … 结束）\n';
    if (/函数/.test(src)) tip += '· 含自定义函数（函数 名(参:类型) 返回 类型 … 结束）\n';
    if (/外部\s*函数/.test(src)) tip += '· 含外部符号声明，转 wasm32-unknown-unknown 时会因零 import 限制而失败\n';
    if (/读文件|写文件|追加文件|弹窗|申请内存/.test(src)) tip += '· 用到系统调用类内置，建议目标保持 x86-64 或 wasm32-wasi\n';
    let out = '这段代码共 ' + lines + ' 行、' + chars + ' 字符。\n';
    out += found.size ? '识别到：\n· ' + [...found].slice(0, 12).join('\n· ') + '\n' : '';
    out += tip ? '结构要点：\n' + tip : '';
    out += '想确认语法是否成立，直接说「诊断当前文件」，我用内核跑一次真实检查。';
    return out;
  }

  async function resolveErrCode(q) {
    const L = Z.lang || {};
    const list = L.errors || [];
    const m = /E\d{3}/i.exec(q);
    if (!m) return '';
    const code = m[0].toUpperCase();
    const hit = list.find((e) => String(e.code).toUpperCase() === code);
    if (!hit) return '错误码 ' + code + ' 不在当前内核错误表内，可能是旧版本残留；说「诊断当前文件」可以拿到最新的真实报错。';
    return code + ' · ' + (hit.name || '') + '\n出处：' + (hit.src || '—') +
      '\n处理建议：先看「问题」面板里定位到的行列，逐项修正后再诊断一次；同类错误连续出现时优先检查上一行是否漏了「结束」。';
  }

  async function genFromSample(keyword) {
    const list = await Z.loadSamples();
    const hit = list.find((n) => n.indexOf(keyword) >= 0);
    if (!hit) return false;
    const r = await Z.call('zhc_fs_read', { path: joinPath(sampleDir(), hit) });
    Z.newDoc(hit, r.content || '');
    Z.toast('已按示例生成：' + hit, 'ok');
    return true;
  }

  /* ---------------- 界面层 E+：智能体接桥（BRIDGE-1.0 · 本机写盘产物） ---------------- */
  function stamp() {
    const d = new Date();
    const p = (n) => String(n).padStart(2, '0');
    return '' + d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '_' + p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds());
  }

  function cellKind(v) {
    const s = String(v == null ? '' : v).trim();
    if (!s) return '文本';
    if (/^(true|false|真|假)$/i.test(s)) return '逻辑';
    if (/^-?\d+$/.test(s)) return '整数';
    if (/^-?(\d+\.\d*|\d*\.\d+)$/.test(s)) return '浮点';
    return '文本';
  }

  function typedValue(v, kind) {
    const s = String(v == null ? '' : v).trim();
    if (!s) return null;
    if (kind === '整数') return parseInt(s, 10);
    if (kind === '浮点') return parseFloat(s);
    if (kind === '逻辑') return /^(true|真)$/i.test(s);
    return s;
  }

  /// 把文本解析成桥要求的表 IR：优先认 markdown 表格，否则每行折成一列。
  function parseTableIR(text) {
    const lines = String(text || '').replace(/\r/g, '').split('\n');
    const piped = lines.map((l) => l.trim()).filter((l) => l.indexOf('|') >= 0 && l.replace(/\|/g, '').replace(/[-:\s]/g, '') !== '');
    let cols = [], rows = [];
    if (piped.length >= 2) {
      const cut = (l) => l.replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
      let body = piped.map(cut);
      if (body[1] && body[1].every((c) => /^:?-{2,}:?$/.test(c))) body = [body[0]].concat(body.slice(2));
      cols = body[0];
      const w = cols.length;
      rows = body.slice(1).map((r) => {
        const x = r.slice(0, w);
        while (x.length < w) x.push('');
        return x;
      });
    } else {
      cols = ['内容'];
      rows = lines.filter((l) => l.trim() !== '').map((l) => [l.trim()]);
    }
    const kinds = cols.map((_, i) => {
      const vals = rows.map((r) => r[i]).filter((v) => String(v == null ? '' : v).trim() !== '');
      if (!vals.length) return '文本';
      const ks = vals.map(cellKind);
      if (ks.every((k) => k === '整数')) return '整数';
      if (ks.every((k) => k === '整数' || k === '浮点')) return '浮点';
      if (ks.every((k) => k === '逻辑')) return '逻辑';
      return '文本';
    });
    return {
      cols: cols.length,
      rows: rows.length,
      ir: {
        列: cols.map((name, i) => ({ 名: name || ('列' + (i + 1)), 类型: kinds[i] })),
        行: rows.map((r) => r.map((v, i) => typedValue(v, kinds[i]))),
      },
    };
  }

  /// 依据问句选择桥方法与产物后缀。
  function pickExport(q) {
    if (/pdf/i.test(q)) return { module: '文档', method: '导出pdf', ext: '.pdf' };
    if (/docx|word|文档/i.test(q)) return { module: '文档', method: '导出docx', ext: '.docx' };
    if (/csv/i.test(q)) return { module: '表', method: '导出csv', ext: '.csv' };
    if (/markdown|md\b/i.test(q)) return { module: '表', method: '导出markdown', ext: '.md' };
    if (/astro/i.test(q)) return { module: '页面', method: '导出astro', ext: '.astro' };
    if (/html|网页/i.test(q)) return { module: '页面', method: '导出html', ext: '.html' };
    return { module: '表', method: '导出xlsx', ext: '.xlsx' };
  }

  /// 导出：取「选中内容 → 当前标签全文」，交给本机桥写盘，回传真实产物路径。
  async function exportViaBridge(q) {
    const src = selectedText() || (Z.activeTab() ? Z.activeTab().content : '');
    if (!src || !src.trim()) {
      return '要导出的内容是空的：先在编辑器里选中表格或文本（不选则导出整篇），再让我导出。';
    }
    const pick = pickExport(q);
    const parsed = parseTableIR(src);
    const path = joinPath(joinPath(projectDir(), '导出'), '智能体_' + stamp() + pick.ext);
    let res;
    try {
      res = await Z.call('zhc_bridge_call', {
        module: pick.module,
        method: pick.method,
        params: { 表: parsed.ir, 路径: path, 标题: 'ZHC 智能体导出' },
      });
    } catch (e) {
      return '桥调用失败：' + Z.fmtErr(e) + '\n可先确认 桥\\zhc_bridge.py 与 python 解释器可用（环境变量 ZHC_PYTHON）。';
    }
    if (!res || res['成功'] !== true) {
      const bad = (res && res['错误']) || {};
      return '导出失败：' + (bad['信息'] || '桥未返回有效结论') + (bad['码'] ? '（' + bad['码'] + '）' : '');
    }
    const okr = res['结果'] || {};
    const out = okr['路径'] || path;
    Z.toast('已导出：' + out, 'ok');
    return '已通过本机桥导出「' + pick.method + '」\n表格：' + parsed.rows + ' 行 × ' + parsed.cols + ' 列\n产物：' + out +
      (okr['字节'] ? '\n体积：' + okr['字节'] + ' 字节' : '') + '\n点输出面板右上角「打开产物目录」即可定位。';
  }

  Z.agentAsk = async function (text) {
    const q = String(text == null ? ($('agentInput') ? $('agentInput').value : '') : text).trim();
    if (!q) return;
    if ($('agentInput')) $('agentInput').value = '';
    Z.showPanel('agent');
    agentSay('user', q);
    const box = agentLog();
    const typing = document.createElement('div');
    typing.className = 'msg bot';
    typing.innerHTML = '<span class="who">智能体</span><div class="bd"><span class="spin"></span> 处理中…</div>';
    if (box) { box.appendChild(typing); box.scrollTop = box.scrollHeight; }

    let ans = '';
    try {
      if (/导出/.test(q) && /xlsx|excel|表格|docx|word|pdf|csv|markdown|md|html|网页|astro/i.test(q)) {
        ans = await exportViaBridge(q);
      } else if (/^(诊断|检查|语法|报错|错误|校验)/.test(q) || /诊断一下|查错/.test(q)) {
        await Z.doCheck();
        const probs = S.problems || [];
        if (probs.length) {
          ans = '内核诊断完成，发现 ' + probs.length + ' 个问题：\n' +
            probs.slice(0, 6).map((p) => '· 第 ' + p.line + ' 行' + (p.col ? ' 第 ' + p.col + ' 列' : '') + '：' + (p.msg || '') + (p.code ? '（' + p.code + '）' : '')).join('\n') +
            '\n已把问题送到「问题」面板，点击条目即可定位。改完说「再诊断一次」。';
        } else {
          ans = '内核诊断通过，没有语法问题。可以直接「编译并运行」，或到「转换中心」选目标产物。';
        }
      } else if (/上次|最近一次/.test(q) && /报错|错误/.test(q)) {
        const probs = S.problems || [];
        ans = probs.length
          ? '最近一次记录到 ' + probs.length + ' 个问题：\n' + probs.slice(0, 6).map((p) => '· 第 ' + p.line + ' 行：' + (p.msg || '')).join('\n')
          : '当前没有未处理的问题记录。需要我现场跑一次诊断吗？说「诊断当前文件」。';
      } else if (/E\d{3}/i.test(q)) {
        ans = await resolveErrCode(q);
      } else if (/解释|说明|什么意思|看懂/.test(q)) {
        const sel = selectedText();
        ans = await explainCode(sel || (Z.activeTab() ? Z.activeTab().content : ''));
      } else if (/运行|跑一下|执行|看看结果/.test(q)) {
        await Z.doRun();
        ans = '已交给内核编译并运行，输出在下方「输出」面板，退出码与耗时也在那里。';
      } else if (/生成|写个|写一个|来一个|示例/.test(q)) {
        const kw = /素数/.test(q) ? '素数' : /阶乘/.test(q) ? '阶乘' : /乘法|循环/.test(q) ? '乘法' : /文件/.test(q) ? '文件' : /内存/.test(q) ? '内存' : '你好';
        const ok = await genFromSample(kw);
        ans = ok
          ? '已按官方示例生成「' + kw + '」程序，并新开标签。可以直接 Ctrl+Enter 运行。'
          : '示例目录里没有找到「' + kw + '」样例，可先确认工作区是否为 D:\\DevEnv\\zhc（示例目录：' + sampleDir() + '）。';
      } else if (/缩进|排版|格式/.test(q)) {
        Z.indentAll();
        ans = '已按 4 空格重排缩进：以「结束」回退一级，以 如果 / 当 / 循环 / 函数 / 遍历 进一级。';
      } else if (/wasm|转换|exe|产物|目标/.test(q)) {
        Z.showPanel('convert');
        ans = '转换中心已打开。三个目标的差别：\n' +
          '· x86-64 原生 → .exe，双击即运行，系统调用类内置全部可用\n' +
          '· wasm32-wasi → .wasm，静态无依赖，可用 wasmtime 加载\n' +
          '· wasm32-unknown-unknown → 零 import 纯计算模块，不含系统调用类内置\n' +
          '选好目标点「开始转换」，成功后可直接打开产物所在目录。';
      } else if (/快捷键|怎么用|帮助|能做什么|功能/.test(q)) {
        ans = '常用操作：Ctrl+Shift+P 命令面板 · Ctrl+S 保存 · Ctrl+Enter 编译并运行 · Ctrl+Shift+B 语法诊断 · ' +
          'Ctrl+Shift+T 转换中心 · Ctrl+J 智能体 · Ctrl+B 侧边栏 · Ctrl+Shift+F 全局查找 · F1 语言手册。\n' +
          '我这边能做的：诊断、解释代码与错误码、按示例生成程序、整理缩进、引导转换。';
      } else {
        ans = '没太听清这句。可以这样说：\n· 诊断当前文件\n· 解释选中代码\n· 为什么报 E011\n· 生成一个求素数的程序\n· 怎么转成 wasm';
      }
    } catch (e) {
      ans = '执行失败：' + (e && e.message ? e.message : Z.fmtErr(e));
    }
    if (typing && typing.parentNode) typing.parentNode.removeChild(typing);
    agentSay('bot', ans);
  };

  function bindAgent() {
    const chips = $('agentChips');
    if (chips) {
      chips.innerHTML = CHIPS.map((c) => '<button class="chip">' + html(c.t) + '</button>').join('');
      chips.querySelectorAll('.chip').forEach((b, i) => {
        b.addEventListener('click', () => Z.agentAsk(CHIPS[i].q));
      });
    }
    const send = $('btnAgentSend');
    if (send) send.addEventListener('click', () => Z.agentAsk());
    const clr = $('btnAgentClear');
    if (clr) clr.addEventListener('click', agentClear);
    const inp = $('agentInput');
    if (inp) {
      inp.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); Z.agentAsk(); }
      });
    }
    agentWelcome();
  }

  /* ============================================================
     界面层 F：快捷键与启动
     ============================================================ */
  const KEYMAP = {
    'ctrl+shift+p': 'palette.open',
    'ctrl+n': 'file.new',
    'ctrl+o': 'file.open',
    'ctrl+s': 'file.save',
    'ctrl+shift+s': 'file.saveAs',
    'ctrl+w': 'file.close',
    'ctrl+b': 'view.sidebar',
    'ctrl+j': 'view.agent',
    'ctrl+f': 'edit.find',
    'ctrl+h': 'edit.replace',
    'ctrl+g': 'edit.goto',
    'ctrl+shift+f': 'view.search',
    'ctrl+shift+m': 'view.problems',
    'ctrl+shift+t': 'view.convert',
    'ctrl+shift+b': 'run.check',
    'ctrl+alt+b': 'convert.build',
    'ctrl+enter': 'run.run',
    'ctrl+`': 'view.dock',
    'ctrl+=': 'view.fontUp',
    'ctrl++': 'view.fontUp',
    'ctrl+-': 'view.fontDown',
    'ctrl+0': 'view.fontReset',
    'f1': 'help.manual',
    'alt+z': 'view.wrap'
  };

  // 命令面板走独立通道（不进 cmdList，命令条数保持 48 不变），但仍注册进命令表，
  // 这样 KEYMAP 里每条键位都能反查到真实可执行命令，不会出现死键位。
  Z.cmd('palette.open', '命令面板', 'Ctrl+Shift+P', () => Z.openPalette());
  Z.KEYMAP = KEYMAP;

  function keyOf(e) {
    let s = '';
    if (e.ctrlKey || e.metaKey) s += 'ctrl+';
    if (e.altKey) s += 'alt+';
    if (e.shiftKey) s += 'shift+';
    let k = e.key;
    if (k === ' ') k = 'space';
    s += String(k).toLowerCase();
    return s;
  }

  function bindKeys() {
    document.addEventListener('keydown', (e) => {
      // 命令面板
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && String(e.key).toLowerCase() === 'p') {
        e.preventDefault();
        Z.openPalette();
        return;
      }
      if (e.key === 'Escape') {
        if ($('paletteMask').classList.contains('show')) { Z.palClose(); return; }
        if (Z.closeMenu) Z.closeMenu();
        if ($('findbar').classList.contains('show')) Z.closeFind();
        if (sheetMask && sheetMask.classList.contains('show')) Z.sheetClose();
        return;
      }
      const k = keyOf(e);
      const cmd = KEYMAP[k];
      if (!cmd) return;
      // 编辑器（TEXTAREA/INPUT）聚焦是常态，只有与原生编辑行为冲突的三个键位让位，
      // 其余全局命令（面板 / 查找 / 保存 / 运行 / 转换 / 帮助）在输入域内照常生效。
      const NATIVE_IN_FIELD = { 'ctrl+z': 1, 'ctrl+y': 1, 'ctrl+a': 1 };
      const inField = e.target && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA');
      if (inField && NATIVE_IN_FIELD[k]) return;
      e.preventDefault();
      Z.run(cmd);
    });
  }

  async function init() {
    // 还原上次的转换目标
    try {
      const tg = localStorage.getItem('zhc.target');
      if (tg) S.target = tg;
    } catch (_) {}
    bindUI();
    bindModal();
    bindToolbar();
    bindAgent();
    bindKeys();
    renderTargets();
    await Z.loadSamples();
    try {
      await Z.boot();
    } catch (e) {
      Z.toast('界面初始化异常：' + Z.fmtErr(e), 'err');
    }
    Z.showPanel('explorer');
  }

  Z.init = init;
  Z.MENUS = MENUS;
  Z.bindUI = bindUI;
  Z.bindModal = bindModal;
  Z.bindToolbar = bindToolbar;
  Z.bindKeys = bindKeys;

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => { init(); });
  } else {
    init();
  }
})();
