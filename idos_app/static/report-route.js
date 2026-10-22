/* One frozen company report inside analysis. Opening a URL never runs analyze. */
(() => {
  'use strict';
  let reader = null, root = null, readonly = false, opening = false;
  const node = id => document.getElementById(id);
  const validCode = value => !value || /^[A-Za-z0-9._-]{1,30}$/.test(value);
  const validVersion = value => !value || /^[A-Za-z0-9_-]{1,100}$/.test(value);
  function routeSelection(locationValue = window.location.href) {
    const url = new URL(locationValue, window.location.href);
    if (url.searchParams.get('tab') !== 'report') return null;
    const code = url.searchParams.get('code') || '', version = url.searchParams.get('version') || '';
    const businessVersion = url.searchParams.get('business_version') || '';
    if (!validCode(code) || !validVersion(version) || (version && !code) ||
        (businessVersion && !/^[a-f0-9]{32}$/.test(businessVersion))) {
      return {error: '报告链接中的公司或版本无效，请从保存目录重新选择。'};
    }
    let section = '';
    try { section = decodeURIComponent(url.hash.slice(1)); } catch { return {error: '报告章节链接无效。'}; }
    return {code: code.toUpperCase(), version, businessVersion,
      section: /^(?:report-[a-z-]+|businessWorkspace|appendix|strategy|materials)$/.test(section) ? section : ''};
  }
  function updateUrl(selection) {
    if (opening || (!readonly && !node('pageReport')?.classList.contains('active'))) return;
    const url = new URL(window.location.href);
    url.pathname = '/analysis';
    url.searchParams.set('tab', 'report');
    url.searchParams.set('code', selection.code);
    url.searchParams.set('version', selection.version);
    if (selection.businessVersion) url.searchParams.set('business_version', selection.businessVersion);
    else url.searchParams.delete('business_version');
    url.hash = selection.section || '';
    history.replaceState(null, '', url.pathname + url.search + url.hash);
  }
  function selected(selection) {
    DISPLAYED_REPORT = selection.report;
    node('reportSrc').textContent = '保存版本 · ' + selection.version.slice(0, 10);
    if (readonly) node('codeInput').value = selection.code;
    updateUrl(selection);
  }
  async function ensure(selection = {}) {
    const container = node('report');
    if (!window.IDOSReportWorkspace) throw Error('报告阅读器尚未加载，请刷新新版页面。');
    if (!reader || root !== container || !container.querySelector('[data-rw="workspace"]')) {
      reader?.destroy(); root = container;
      container.replaceChildren();
      reader = window.IDOSReportWorkspace.mount(container, {...selection, onClear: () => {DISPLAYED_REPORT = null;}, onSelect: selected});
      await reader.ready;
    } else if (selection.code || selection.version) await reader.open(selection);
    return reader;
  }
  async function show(result) {
    const report = result.research_report;
    if (report?.version && report.company?.code) {
      try { await ensure({code: report.company.code, version: report.version}); }
      catch (error) { node('report').textContent = error.message; }
      return;
    }
    DISPLAYED_REPORT = null;
    if (result.research_report_error) {
      node('report').textContent = result.research_report_error;
      return;
    }
    // Old unsaved text remains an explicitly labelled historical fallback.
    if (result.idos_report?.report) {
      reader?.destroy(); reader = null;
      node('reportSrc').textContent = '旧版未冻结解读';
      node('report').replaceChildren();
      const notice = document.createElement('p');
      notice.textContent = '这段旧版解读没有绑定冻结研究版本。保存的正式 IDOS 报告可通过上方“查看已保存报告”打开。';
      const body = document.createElement('div');
      window.renderChatMarkdown(body, result.idos_report.report);
      node('report').append(notice, body);
      return;
    }
    try { await ensure({code: result.data?.code || ''}); }
    catch (error) { node('report').textContent = error.message; }
  }
  async function init() {
    const selection = routeSelection();
    if (!selection) return;
    readonly = true;
    document.body.classList.add('report-only');
    node('results').classList.remove('hidden');
    opening = true;
    goStep(6);
    try {
      if (selection.error) throw Error(selection.error);
      await ensure(selection);
    } catch (error) { node('report').textContent = error.message; }
    finally { opening = false; }
    if (!selection.error) activate();
  }
  function leaveReadonly() {
    readonly = false; document.body.classList.remove('report-only');
    const url = new URL(window.location.href);
    for (const key of ['tab', 'version', 'business_version']) url.searchParams.delete(key);
    if (CURRENT?.data?.code) url.searchParams.set('code', CURRENT.data.code);
    if (/^#(?:report-|appendix|strategy|businessWorkspace)/.test(url.hash)) url.hash = '';
    history.replaceState(null, '', url.pathname + url.search + url.hash);
  }
  function activate() { const selection = reader?.getSelection(); if (selection?.code) updateUrl(selection); }
  function clear(message = '') { reader?.destroy(); reader = null; DISPLAYED_REPORT = null; node('report').textContent = message; }
  window.IDOSReportRoute = {init, show, activate, clear, leaveReadonly, active: () => readonly, routeSelection};
  if (typeof module !== 'undefined' && module.exports) module.exports = {routeSelection};
})();
