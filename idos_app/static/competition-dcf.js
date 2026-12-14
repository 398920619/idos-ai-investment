(function (global) {
  'use strict';
  const num = value => typeof value === 'number' && Number.isFinite(value);
  const fields = [
    ['price','售价变化（%）',0], ['volume','销量变化（%）',0],
    ['baseMargin','基期营业利润率（%）',null], ['margin','情景营业利润率变动（百分点）',0],
    ['tax','经营所得税率（%）',null], ['da','折旧摊销增量',0],
    ['capex','资本支出增量',0], ['nwc','新增营运资金投入的变动',0],
  ];
  function project(v) {
    if (fields.some(([key]) => !num(v[key]))) return {error:'请补齐各项情景假设。'};
    if (v.price < -100 || v.volume < -100 || v.tax < 0 || v.tax > 100 ||
        v.baseMargin > 100 || v.baseMargin + v.margin > 100) {
      return {error:'售价、销量降幅至多 100%，税率须在 0–100%，营业利润率最高为 100%。'};
    }
    const revenue = 100 * (1 + v.price / 100) * (1 + v.volume / 100);
    const ebit = revenue * (v.baseMargin + v.margin) / 100;
    const afterTax = profit => profit - Math.max(0,profit) * v.tax / 100;
    const nopatDelta = afterTax(ebit) - afterTax(v.baseMargin);
    const change = nopatDelta + v.da - v.capex - v.nwc;
    if (![revenue, ebit, change].every(num)) return {error:'数值超出可计算范围。'};
    return {revenue, ebit, nopatDelta, change};
  }
  const make = (tag, text) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const format = number => number.toLocaleString('zh-CN', {maximumFractionDigits:3});

  function mount(host, card, company={}) {
    if (!host || !card || !(card.valuation?.drivers || []).length || company.is_financial) return;
    const details = make('details');
    details.className = 'competition-dcf';
    details.append(make('summary','试算竞争变化对单期自由现金流的影响'));
    host.append(details);
    details.append(make('p','以基期收入 100 元为单位。售价和销量共同决定情景收入，情景营业利润率由你填写。折旧、资本支出和营运资金的变动均以元计。'));
    const controls = {}, grid = make('div');
    grid.className = 'cc-dcf-inputs';
    for (const [key,label,initial] of fields) {
      const wrap = make('label',label), input = make('input');
      input.type = 'number'; input.step = 'any'; input.value = initial === null ? '' : String(initial);
      if (initial === null) input.placeholder = '请输入';
      wrap.append(input); grid.append(wrap); controls[key] = input;
    }
    const stockMargin = num(company.operating_ebit) && company.revenue > 0
      ? 100 * company.operating_ebit / company.revenue : null;
    if (num(stockMargin)) controls.baseMargin.value = String(+stockMargin.toFixed(5));
    if (num(company.normalized_tax_rate) && company.normalized_tax_rate >= 0 && company.normalized_tax_rate <= 1) {
      controls.tax.value = String(+(company.normalized_tax_rate * 100).toFixed(5));
    }
    if (num(stockMargin) || controls.tax.value !== '') {
      details.append(make('p','初始财务输入取自当前公司快照，财报期末 '+(company.report_date || '未记录')+'。'));
    }
    const result = make('output'), trace = make('p'), sample = make('button','载入示例：营业利润率下降 1 个百分点');
    sample.type = 'button'; sample.className = 'btn';
    result.setAttribute('aria-live','polite');
    function update() {
      const v = Object.fromEntries(Object.entries(controls).map(([key,input]) =>
        [key, input.value.trim() === '' ? null : Number(input.value)]));
      const calc = project(v);
      if (calc.error) { result.textContent = calc.error; trace.textContent = ''; return; }
      result.textContent = '每 100 元基期收入，单期 FCFF 变化 '+format(calc.change)+' 元。';
      trace.textContent = '情景收入 '+format(calc.revenue)+' 元，营业利润 '+format(calc.ebit)+' 元。税后经营利润变化 '+
        format(calc.nopatDelta)+'，加折旧摊销变化 '+format(v.da)+'，减资本支出变化 '+format(v.capex)+'，减营运资金新增投入变化 '+format(v.nwc)+'。亏损当期税额按零估算。';
    }
    sample.addEventListener('click', () => {
      for (const [key,,initial] of fields) controls[key].value = String(initial ?? 0);
      controls.baseMargin.value = '10'; controls.margin.value = '-1'; controls.tax.value = '25'; update();
    });
    grid.addEventListener('input',update);
    details.append(grid, sample, result, trace, make('small','此测算只计算相对于基期的现金流变化。金额为情景假设，正式 DCF 参数须单独确认。'));
    update();
  }

  const mounted = new WeakMap();
  function valuation(host, stock) {
    if (!host) return;
    const raw = String(stock?.as_of || stock?.fetched_at || '').replaceAll('/','-');
    const at = /^(\d{4})(\d\d)(\d\d)/.test(raw) ? raw.replace(/^(\d{4})(\d\d)(\d\d).*$/,'$1-$2-$3') : raw.slice(0,10);
    const identity = [stock?.code, at, stock?.report_date, stock?.operating_ebit, stock?.revenue, stock?.normalized_tax_rate, stock?.is_financial].join('|');
    if (mounted.get(host) === identity) return;
    mounted.set(host,identity); host.replaceChildren(); host.hidden = true;
    if (!stock?.code || !/^\d{4}-\d{2}-\d{2}$/.test(at) || stock.is_financial) return;
    host.hidden = false;
    const details = make('details'), body = make('div');
    details.append(make('summary','竞争格局对 DCF 的影响'),body); host.append(details);
    let state = 'idle';
    const load = async () => {
      if (!details.open || state !== 'idle') return;
      state='loading'; body.textContent='正在读取截至 '+at+' 的竞争证据…';
      try {
        const response=await fetch('/api/research/competition?'+new URLSearchParams({code:stock.code,as_of:at}));
        if (!response.ok) throw Error('竞争证据暂未载入');
        const card=await response.json();
        if (mounted.get(host) !== identity) return;
        body.replaceChildren();
        body.append(make('p',card.scope+' · 证据截止 '+at),make('p',card.summary));
        for (const driver of card.valuation?.drivers || []) {
          const line=make('p'); line.append(make('strong',driver.label+'　'),document.createTextNode(driver.impact || driver.evidence || ''));
          for (const id of (driver.observation_ids || []).slice(0,2)) {
            const a=make('a',' 原始数据'); a.href='/data?'+new URLSearchParams({id,as_of:at});line.append(a);
          }
          body.append(line);
        }
        mount(body,card,stock); state='ready';
      } catch (error) {
        if (mounted.get(host) !== identity) return;
        state='idle'; body.textContent=error.message+'，可重新展开。';
      }
    };
    details.addEventListener('toggle',load);
  }
  global.IDOSCompetitionDCF = {mount,valuation,project};
})(typeof window === 'undefined' ? globalThis : window);
