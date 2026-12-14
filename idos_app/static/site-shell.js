/* Shared task navigation and safe update notices. Never discard active research. */
(() => {
  'use strict';
  const primaryLinks = [
    ['发现与估值', '/'], ['公司研究', '/analysis'], ['组合风险', '/studio#risk'],
    ['研究复盘', '/studio#review'], ['问题反馈', '/studio#feedback'],
  ];
  const secondaryLinks = [
    ['已保存报告', '/analysis?tab=report'], ['经济预测', '/economy'],
    ['全球政策', '/policy'], ['数据查询', '/data'], ['问题诊断', '/studio#upgrades'],
  ];
  function currentTask(href) {
    const url = new URL(href, 'http://localhost');
    if (url.pathname === '/') return '/';
    if (url.pathname === '/analysis' || url.pathname === '/reports') return '/analysis';
    if (url.pathname !== '/studio') return null;
    if (url.hash === '#risk') return '/studio#risk';
    if (url.hash === '#review') return '/studio#review';
    if (url.hash === '#reports') return '/analysis';
    if (url.hash === '#feedback' || url.hash === '#upgrades' || !url.hash) return '/studio#feedback';
    return null;
  }
  function currentDestination(href, currentHref) {
    const current = new URL(currentHref, 'http://localhost');
    const target = new URL(href, current);
    if (!['http:', 'https:'].includes(target.protocol) || target.origin !== current.origin) return false;
    if (current.pathname === '/reports' && href === '/analysis?tab=report') return true;
    if (current.pathname !== target.pathname) return false;
    for (const [key, value] of target.searchParams) if (current.searchParams.get(key) !== value) return false;
    return target.hash ? target.hash === current.hash : !current.hash || target.pathname !== '/studio';
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {primaryLinks, secondaryLinks, currentTask, currentDestination};
  if (typeof document === 'undefined') return;
  document.body.classList.add('idos-readable');
  if (!document.getElementById('idos-shell-styles')) {
    const sheet = document.createElement('link');
    sheet.id = 'idos-shell-styles'; sheet.rel = 'stylesheet';
    sheet.href = '/static/site-shell.css?v=20261022-tasks';
    document.head.append(sheet);
  }
  const nav = document.querySelector('[data-idos-nav]') || document.querySelector('header nav');
  let primary, secondary;
  if (nav) {
    const shared = new Set([...primaryLinks, ...secondaryLinks].map(([, href]) => href));
    shared.add('/reports');
    // Preserve page anchors and existing actions, including payment handlers.
    const extras = [...nav.querySelectorAll('a')].filter(a => !shared.has(a.getAttribute('href')));
    nav.replaceChildren(); nav.classList.add('idos-site-nav');
    nav.setAttribute('aria-label', '研究任务与工具');
    nav.closest('header')?.classList.add('idos-shell-header');
    nav.parentElement?.classList.add('idos-shell-row');
    function group(label, className, links) {
      const container = document.createElement('div');
      container.className = className; container.setAttribute('role', 'group');
      container.setAttribute('aria-label', label);
      for (const [text, href] of links) {
        const link = document.createElement('a'); link.textContent = text; link.href = href;
        container.append(link);
      }
      nav.append(container);
      return container;
    }
    primary = group('主要研究任务', 'idos-nav-primary', primaryLinks);
    secondary = group('报告、资料与本页工具', 'idos-nav-secondary', secondaryLinks);
    secondary.append(...extras);
  }
  function refreshActive() {
    if (!nav) return;
    const active = currentTask(location.href);
    for (const link of primary.querySelectorAll('a')) {
      link.removeAttribute('aria-current');
      if (link.getAttribute('href') === active) link.setAttribute('aria-current', active.includes('#') ? 'location' : 'page');
    }
    for (const link of secondary.querySelectorAll('a')) {
      link.removeAttribute('aria-current');
      if (currentDestination(link.getAttribute('href'), location.href)) link.setAttribute('aria-current', 'location');
    }
  }
  refreshActive();
  window.addEventListener('hashchange', refreshActive);
  window.addEventListener('popstate', refreshActive);
  window.IDOSSiteShell = {refreshActive};
  const build = document.querySelector('meta[name="idos-build"]')?.content;
  let shown = false, revision = null;
  async function check() {
    try {
      const response = await fetch('/api/app-version', {cache: 'no-store'});
      if (!response.ok) return;
      const current = await response.json();
      const changed = (build && current.build !== build) || (revision && current.revision !== revision);
      revision = current.revision;
      if (!changed || shown) return;
      shown = true;
      const note = document.createElement('aside');
      note.className = 'idos-update-notice'; note.setAttribute('role', 'status');
      const text = document.createElement('p');
      text.textContent = 'IDOS 有新版本。当前研究仍保留在本页；完成或导出后，可以打开新版。';
      const link = document.createElement('a');
      link.href = location.pathname + location.search + location.hash;
      link.target = '_blank'; link.rel = 'noopener'; link.textContent = '在新页面打开新版';
      note.append(text, link); document.body.append(note);
    } catch { /* Update checks must never interrupt the current task. */ }
  }
  check(); setInterval(check, 120000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { refreshActive(); check(); } });
})();
