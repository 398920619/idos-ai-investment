/* A compact view of the shared macro snapshot; no second prediction engine. */
(function(global) {
  'use strict';
  let request = 0;
  const finite = v => typeof v === 'number' && Number.isFinite(v);
  const number = v => finite(v) ? v.toLocaleString('zh-CN', {maximumFractionDigits: 2}) : '未取得';
  function trendCard(trend = {}) {
    const available = trend.status === 'available' && finite(trend.change_pp) && ['上行','下行','横盘'].includes(trend.direction);
    const periods = trend.rows || [];
    return {available, arrow: available ? ({上行:'↑',下行:'↓',横盘:'→'}[trend.direction] || '·') : '—',
      direction: available ? trend.direction : '无法判断',
      change: available ? (trend.change_pp > 0 ? '+' : '') + number(trend.change_pp) + ' 个百分点' : '未取得有效变化',
      window: periods.length ? periods[0].period + ' → ' + periods.at(-1).period : '观察期未取得',
      reason: available ? trend.method || '比较窗口见完整经济预测' : trend.reason || '数据或观察窗口不足'};
  }
  const make = (tag, text, className) => { const e = document.createElement(tag); if(text != null)e.textContent = String(text); if(className)e.className = className; return e; };
  async function load() {
    const root = document.getElementById('companyMacroSummary');
    if (!root) return;
    const id = ++request, company = CURRENT?.data || {};
    root.replaceChildren(make('p', '正在读取同一份宏观观察…'));
    try {
      const response = await fetch('/api/economy/snapshot', {cache: 'no-store'});
      const data = await response.json();
      if (!response.ok) throw Error(data.detail || '宏观摘要暂不可用');
      if (id !== request || company !== CURRENT?.data) return;
      ECON = data; global.__LAST_ECON__ = data;
      root.replaceChildren(make('h3', (company.name || company.code || '当前公司') + ' · 宏观观察'));
      root.append(make('p','中美按各自观察口径并排展示；点的距离不用于比较经济强弱。','msg'));
      const grid = make('div', null, 'company-macro-grid');
      for (const item of data.clock || []) {
        if(global.IDOSMacroDashboard?.clockChartHtml){
          const chart=make('div');chart.innerHTML=global.IDOSMacroDashboard.clockChartHtml(item,{compact:true});grid.append(chart);continue;
        }
        const card = make('section', null, 'company-macro-card');
        card.append(make('h4', item.region || '地区'));
        const signals = make('div', null, 'company-macro-signals');
        for (const [key, label] of [['gdp','增长动能'],['cpi','通胀动能']]) {
          const signal = trendCard(item.trend_evidence?.[key]), cell = make('div');
          cell.append(make('span', label),make('strong', signal.arrow+' '+signal.direction),make('span', signal.change),make('small',signal.window));
          if(!signal.available)cell.append(make('small',signal.reason));
          signals.append(cell);
        }
        card.append(signals);
        const detail = make('details');detail.append(make('summary','数值水平与判断口径'));
        detail.append(make('p','GDP '+number(item.growth)+'%；CPI同比 '+number(item.inflation)+'%。'),make('p',item.method || '口径须核对。'));
        for (const key of ['gdp','cpi']) detail.append(make('p',trendCard(item.trend_evidence?.[key]).reason));
        card.append(detail);grid.append(card);
      }
      if(!grid.children.length)grid.append(make('p','本次未取得中美趋势证据，请在经济预测页查看数据状态。'));
      root.append(grid,make('p','本公司研究线索：需求 → 销量与定价；利率 → 融资与折现；汇率 → 海外收入与采购。传导仍须结合业务核验。','msg'));
      const a = make('a', '查看中美经济时钟、GDP/CPI 趋势与三年展望 →');a.href = '/economy#macro-observation';root.append(a);
      const meta = make('details');meta.append(make('summary','来源与快照标识'),make('p','获取时间 '+(data.as_of || '未记录')+'；不是各指标的公布时间。'));
      if(data.forecast_id)meta.append(make('p','完整预测保存记录 '+data.forecast_id));root.append(meta);
    } catch (error) { if (id === request) root.replaceChildren(make('p', error.message)); }
  }
  global.IDOSCompanyMacro = {load,trendCard};
  if(typeof module !== 'undefined' && module.exports)module.exports = {trendCard};
})(typeof window !== 'undefined' ? window : globalThis);
