/* One frozen company report inside analysis. Opening a URL never runs analyze. */
(() => {
  'use strict';
  let reader = null, root = null, readonly = false, opening = false, displayRevision = 0;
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
    const revision = ++displayRevision;
    const report = result.research_report;
    const preview = result.research_report_state === 'preview' || (!result.research_report_state &&
      /^> 快速财务摘要/.test(report?.reader_markdown || report?.markdown || ''));
    if (preview && report) {
      reader?.destroy(); reader = null; DISPLAYED_REPORT = null;
      node('reportSrc').textContent = '本次摘要 · 尚未保存';
      const host = node('report'); host.replaceChildren(); host.classList.add('idos-report-workspace');
      const make = (tag, text) => {const item = document.createElement(tag); item.textContent = text; return item;};
      const company = report.company || result.data || {}, code = company.code || result.data?.code;
      const summary = make('section', ''); summary.className = 'rw-overview';
      summary.append(make('h2', (company.name || code || '本次分析') + (code ? '（' + code + '）' : '')),
        make('p', '快速财务摘要 · 尚未保存为报告版本'),
        make('p', '财务期间 ' + (company.report_date || result.data?.report_date || '未记录') +
          ' · 行情 ' + (company.currency || result.data?.currency || '未记录') +
          ' / 估值 ' + (report.valuation?.currency || result.valuation?.currency || '未记录')),
        make('p', '本次只完成快速计算，没有生成并保存完整公司研究。可查看已有报告，或运行完整分析继续研究。'));
      const saved = make('button', '查看该公司的已保存报告（不调用 AI）'); saved.type = 'button';
      saved.onclick = async () => {
        if (saved.disabled || revision !== displayRevision) return;
        saved.disabled = true;
        try {await ensure({code: code || ''});}
        catch (error) {if (revision === displayRevision) {saved.disabled = false; summary.append(make('p', error.message));}}
      };
      if (code) summary.append(saved);
      summary.append(make('p', '已有报告仍保留其原日期、资料和假设；完整研究需要在顶部明确选择完整分析后运行。'));
      const details = make('details', ''); details.append(make('summary', '查看本次快速摘要与计算依据'));
      const body = make('div', ''); body.className = 'rw-markdown';
      const text = report.reader_markdown || report.markdown || '本次未返回可展示的摘要。';
      if (window.renderChatMarkdown) window.renderChatMarkdown(body, text); else body.append(make('pre', text));
      details.append(body); host.append(summary, details);
      return;
    }
    if (report?.version && report.company?.code) {
      try { await ensure({code: report.company.code, version: report.version}); }
      catch (error) { if (revision === displayRevision) node('report').textContent = error.message; }
      return;
    }
    DISPLAYED_REPORT = null;
    if (result.research_report_error) {
      reader?.destroy(); reader = null;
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
    catch (error) { if (revision === displayRevision) node('report').textContent = error.message; }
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
  function clear(message = '') { displayRevision++; reader?.destroy(); reader = null; DISPLAYED_REPORT = null; node('report').textContent = message; }
  window.IDOSReportRoute = {init, show, activate, clear, leaveReadonly, active: () => readonly, routeSelection};
  if (typeof module !== 'undefined' && module.exports) module.exports = {routeSelection};
})();
