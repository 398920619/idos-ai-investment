/* Frozen competition observations from the company report. All dates and evidence
   links use the report's own research cutoff. */
(function (global) {
  'use strict';

  function node(tag, text, className) {
    const element = document.createElement(tag);
    if (text != null) element.textContent = text;
    if (className) element.className = className;
    return element;
  }

  const numeric = Number.isFinite;
  const formatted = new Intl.NumberFormat('zh-CN', {maximumFractionDigits: 4});

  function amount(point, unit) {
    if (numeric(point.value)) return formatted.format(point.value) + ' ' + unit;
    if (numeric(point.low) && numeric(point.high)) {
      return formatted.format(point.low) + ' 至 ' + formatted.format(point.high) + ' ' + unit;
    }
    return '缺数';
  }

  function evidenceLink(id, label, cutoff) {
    const query = new URLSearchParams({id});
    if (cutoff) query.set('as_of', cutoff);
    const a = node('a', label);
    a.href = '/data?' + query;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }

  function citedValue(label, ids, sources, cutoff) {
    const refs = [...new Set(ids || [])].map(id => sources.get(id)).filter(Boolean);
    if (!refs.length) return node('span', label);
    if (refs.length === 1) {
      const a = evidenceLink(refs[0].id, label, cutoff);
      a.title = refs[0].name + ' · ' + refs[0].period + ' · 查看数据与来源';
      return a;
    }
    const details = node('details', null, 'competition-citations');
    details.append(node('summary', label));
    for (const row of refs) {
      details.append(evidenceLink(row.id, row.period + ' · ' + row.name, cutoff));
    }
    return details;
  }

  // A shared zero-based scale within each unit keeps the series comparable.
  // A range is drawn between its endpoints with neither an inferred midpoint nor a sign reversal.
  function comparisonChart(chart, sources, cutoff) {
    const figure = node('figure', null, 'competition-chart');
    figure.append(node('figcaption', chart.title));
    if (chart.scope) figure.append(node('p', chart.scope, 'competition-caption'));
    const series = chart.series || [];
    const points = series.flatMap(row => row.points || []);
    const values = points.flatMap(p => numeric(p.value) ? [p.value] :
      (numeric(p.low) && numeric(p.high) ? [p.low, p.high] : []));
    if (!values.length) {
      figure.append(node('p', '该截止日缺少同口径观测。'));
      return figure;
    }

    const periods = chart.periods?.length ? chart.periods : [...new Set(points.map(p => p.period))].sort();
    const low = Math.min(0, ...values), high = Math.max(0, ...values);
    const position = value => ((value - low) / (high - low || 1) * 100) + '%';
    const frame = node('div', null, 'competition-table-wrap'), table = node('table');
    frame.tabIndex = 0;
    frame.setAttribute('role', 'region');
    frame.setAttribute('aria-label', chart.title + ' · 各期可核对数值');
    const head = node('thead'), header = node('tr'), unit = chart.unit || '';
    for (const name of ['指标' + (unit ? '（' + unit + '）' : ''), ...periods]) {
      const column = node('th', name);
      column.scope = 'col';
      header.append(column);
    }
    head.append(header);
    const body = node('tbody');
    for (const seriesRow of series) {
      const tr = node('tr'), label = node('th', seriesRow.label);
      label.scope = 'row';
      tr.append(label);
      const byPeriod = new Map((seriesRow.points || []).map(p => [p.period, p]));
      for (const period of periods) {
        const p = byPeriod.get(period), cell = node('td');
        if (p && (numeric(p.value) || numeric(p.low) && numeric(p.high))) {
          cell.append(citedValue(amount(p, unit), p.observation_ids, sources, cutoff));
          const track = node('div', null, 'competition-track'), bar = node('span'), zero = node('i');
          track.setAttribute('aria-hidden', 'true');
          const isRange = !numeric(p.value);
          const start = isRange ? p.low : Math.min(0, p.value);
          const end = isRange ? p.high : Math.max(0, p.value);
          bar.style.left = position(start);
          bar.style.width = ((end - start) / (high - low || 1) * 100) + '%';
          if (isRange) bar.className = 'competition-range';
          zero.style.left = position(0);
          track.append(bar, zero);
          cell.append(track);
        } else {
          cell.append(node('span', '缺数', 'competition-caption'));
        }
        tr.append(cell);
      }
      body.append(tr);
    }
    table.append(head, body);
    frame.append(table);
    figure.append(frame);
    return figure;
  }

  function labelled(host, label, value) {
    if (!value) return;
    const p = node('p');
    p.append(node('strong', label + '　'), node('span', value));
    host.append(p);
  }

  function renderPanel(key, analysis, sources) {
    const panel = analysis[key], section = node('section', null, 'competition-panel');
    section.append(node('h4', panel.title));
    if (panel.status) section.append(node('span', panel.status, 'competition-state'));
    if (panel.conclusion) section.append(node('p', panel.conclusion));
    const charts = (analysis.charts || []).filter(chart => chart.section === key);
    for (const chart of charts) section.append(comparisonChart(chart, sources, analysis.as_of));
    if (panel.stage) labelled(section,'行业产能阶段',panel.stage);
    if (panel.projects?.length) {
      const projects = node('details');
      projects.append(node('summary','项目进度与原始公告'));
      for (const event of panel.projects) {
        const item = node('div', null, 'competition-row');
        const link = node('a','公司公告');
        if (event.source?.startsWith('https://')) link.href = event.source;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        item.append(node('strong',event.date+' · '+event.status+' · '+event.title),node('p',event.note),link);
        projects.append(item);
      }
      section.append(projects);
    }
    labelled(section, '下期看什么', panel.watch);
    labelled(section, '什么会推翻判断', panel.counter);
    if (panel.rows?.length) {
      const details = node('details');
      details.append(node('summary', '核对指标、期间与依据'));
      for (const row of panel.rows) {
        const item = node('div', null, 'competition-row');
        item.append(node('strong', row.label));
        item.append(citedValue(row.value ?? '缺数', row.observation_ids, sources, analysis.as_of));
        if (row.note) item.append(node('p', row.note, 'competition-caption'));
        details.append(item);
      }
      section.append(details);
    }
    if (panel.framework?.length) {
      const phases = node('details');
      phases.append(node('summary', '产能周期的判断依据'));
      for (const phase of panel.framework) {
        const item = node('section', null, 'competition-row');
        item.append(node('strong', phase.stage));
        labelled(item, '信号', phase.signal);
        labelled(item, '确认条件', phase.confirm);
        labelled(item, '反证', phase.counter);
        phases.append(item);
      }
      section.append(phases);
    }
    return section;
  }

  function mount(host, analysis, company) {
    const content = node('section', null, 'competition-view');
    content.dataset.rwSection = 'industry-competition';
    content.setAttribute('aria-label', '竞争格局');
    content.append(node('h3', '竞争格局'), node('p', [analysis.scope, analysis.as_of].filter(Boolean).join(' · '), 'competition-caption'));
    if (analysis.summary) content.append(node('p', analysis.summary, 'competition-summary'));
    const headlines = node('dl', null, 'competition-headlines');
    for (const question of analysis.headline || []) {
      const group = node('div');
      group.append(node('dt', question.question), node('dd', question.answer));
      headlines.append(group);
    }
    if (headlines.children.length) content.append(headlines);
    const sources = new Map((analysis.sources || []).map(row => [row.id, row]));
    for (const key of ['horizontal', 'capacity', 'vertical']) {
      if (analysis[key]) content.append(renderPanel(key, analysis, sources));
    }
    if (analysis.valuation?.drivers?.length) {
      const d = node('details');
      d.append(node('summary', '竞争变化如何影响估值'));
      if (analysis.valuation.scope) d.append(node('p', analysis.valuation.scope));
      for (const driver of analysis.valuation.drivers) {
        const item = node('div', null, 'competition-row');
        item.append(node('strong', driver.label), node('p', driver.impact));
        if (driver.evidence) item.append(citedValue(driver.evidence, driver.observation_ids, sources, analysis.as_of));
        d.append(item);
      }
      global.IDOSCompetitionDCF?.mount(d, analysis, company);
      content.append(d);
    }
    host.append(content);
  }
  global.IDOSCompetitionView = {mount};
})(window);
