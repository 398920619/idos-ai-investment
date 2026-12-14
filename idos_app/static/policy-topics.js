(function () {
  'use strict';
  const make = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const link = (url, label) => {
    const node = make('a', label);
    if (/^https:\/\//.test(url || '')) {
      node.href = url;
      node.target = '_blank';
      node.rel = 'noopener noreferrer';
    }
    return node;
  };
  async function request(path, refresh = false) {
    const response = await fetch('/api/policy/' + path, {method:refresh ? 'POST' : 'GET', cache:'no-store'});
    const data = await response.json();
    if (!response.ok) throw Error(data.detail || '资料暂未取得。');
    return data;
  }
  const percent = value => (value*100).toFixed(2)+'%';
  const pp = value => (value >= 0 ? '+' : '')+(value*100).toFixed(2)+' 个百分点';
  const money = value => (value/1000).toFixed(2)+' 万亿美元';
  const metric = (label, value, note) => {
    const card = make('div', null, 'policy-metric');
    card.append(make('span',label),make('strong',value),make('small',note));
    return card;
  };
  function table(headers, rows) {
    const wrap = make('div',null,'scroll');
    const table = make('table');
    const head = make('tr');
    for (const label of headers) head.append(make('th',label));
    table.append(head);
    for (const row of rows) {
      const line = make('tr');
      for (const value of row) line.append(make('td',value));
      table.append(line);
    }
    wrap.append(table);
    return wrap;
  }
  function waterfall(facts) {
    const wrap = make('figure',null,'debt-waterfall');
    const contributions = [
      ['利息与增长',facts.carry], ['初级赤字',facts.primary_deficit],
      ['存量流量调整',facts.residual],
    ];
    const steps = [];
    let total = 0;
    for (const [label,value] of contributions) {
      steps.push({label,value,start:total,end:total+value});
      total += value;
    }
    steps.push({label:'债务率净变化',value:total,start:0,end:total});
    const lo = Math.min(0,...steps.flatMap(x=>[x.start,x.end]));
    const hi = Math.max(0,...steps.flatMap(x=>[x.start,x.end]));
    const domain = Math.max(.001,hi-lo);
    for (const step of steps) {
      const row = make('div',null,'policy-bar-row');
      const track = make('div',null,'policy-bar-track');
      const bar = make('span',null,step.value < 0 ? 'policy-bar policy-bar-negative' : 'policy-bar');
      bar.style.left = (Math.min(step.start,step.end)-lo)/domain*100+'%';
      bar.style.width = Math.abs(step.value)/domain*100+'%';
      track.append(bar);
      row.append(make('span',step.label),track,make('strong',pp(step.value)));
      wrap.append(row);
    }
    wrap.append(make('figcaption','每条从前一项累计值起算，最后一条是净变化。存量流量调整为债务余额变化与财政赤字之差。'));
    return wrap;
  }
  function maturityPanel(data, onChange) {
    const area = make('section',null,'policy-topic-sub');
    const status = make('p',null,'muted');
    status.setAttribute('role','status');
    const button = make('button','更新财政部逐券数据');
    button.type = 'button';
    button.onclick = async () => {
      button.disabled = true;
      status.textContent = '正在读取财政部公开数据…';
      try {
        await request('debt/maturity/refresh',true);
        onChange(await request('debt'),'到期结构已更新。');
      } catch (error) {
        status.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    };
    area.append(make('h3','存量国债到期结构'),button,status);
    const maturity = data.maturity;
    if (!maturity) {
      area.append(make('p','待取得逐券明细。'));
      return area;
    }
    area.append(make('p',maturity.as_of+' · '+maturity.count+' 只证券 · '+maturity.basis,'muted'));
    const max = Math.max(...maturity.buckets.map(x=>x.amount));
    for (const row of maturity.buckets) {
      const barRow = make('div',null,'policy-bar-row');
      const track = make('div',null,'policy-bar-track');
      const bar = make('span',null,'policy-bar');
      bar.style.width = row.amount/max*100+'%';
      track.append(bar);
      barRow.append(make('span',row.label),track,make('strong',money(row.amount)));
      area.append(barRow);
    }
    area.append(link(maturity.source,'财政部逐券原表'));
    area.append(make('p','TIPS '+money(data.composition.tips)+' · 浮息票据 '+money(data.composition.floating)+'（'+data.year+' 财年末，公众持有）','muted'));
    return area;
  }
  function renderDebt(host, data, status) {
    const f = data.facts;
    const latest = data.years.at(-1);
    const grid = make('div',null,'policy-metric-grid');
    grid.append(metric('公众持有债务／GDP',percent(f.end),'上财年 '+percent(f.start)),
      metric('公众持有债务',money(latest.public_debt),'同比 '+percent(f.public_debt_growth)),
      metric('联邦总债务',money(latest.gross_debt),'同比 '+percent(f.gross_debt_growth)),
      metric('稳债所需初级余额调整',pp(f.adjustment_needed),'实际与可容许初级赤字之差'));
    host.replaceChildren(make('p',data.year+' 财年 · 财政年度截至 9 月末 · 原始资料核对 '+data.verified_at,'muted'),grid);
    if (status) host.append(make('p',status,'muted'));
    host.append(make('h3','债务率变动分解'),waterfall(f));
    host.append(table(['指标','实际与口径'], [
      ['名义 GDP、实际 GDP 和 GDP 平减指数增速',percent(f.nominal_growth)+' / '+percent(f.real_growth)+' / '+percent(f.deflator_growth)],
      ['预算隐含存量利息成本',percent(f.effective_rate)+' · 净利息支出／期初公众持有债务'],
      ['名义增长减存量利息成本',pp(f.growth_spread)],
      ['实际／可容许的初级赤字占 GDP',percent(f.primary_deficit)+' / '+percent(f.stabilizing_primary_deficit)],
      ['净利息／财政收入',percent(f.interest_to_revenue)],
      ['CPI／PCE 同比 · '+data.inflation.period,percent(data.inflation.cpi_yoy)+' / '+percent(data.inflation.pce_yoy)+' · 同月比较，季调指数'],
      ['市场融资参考 · '+data.market_yield.period,'一年期 '+percent(data.market_yield.one_year)+' · 十年期 '+percent(data.market_yield.ten_year)+' · 二级市场常数期限'],
    ]));
    host.append(maturityPanel(data, (fresh,message)=>renderDebt(host,fresh,message)));
    const scenario = make('section',null,'policy-topic-sub');
    const select = make('select');
    select.setAttribute('aria-label','选择债务压力情景');
    for (const [i, item] of data.scenarios.entries()) {
      const option = make('option',item.name);
      option.value = String(i);
      select.append(option);
    }
    const output = make('div');
    const show = () => {
      const path = data.scenarios[Number(select.value)];
      output.replaceChildren(table(['财年','债务／GDP','名义增长','有效利息成本','初级赤字／GDP'],
        path.rows.map(r=>[String(r.year),percent(r.ratio),percent(r.nominal_growth),percent(r.effective_rate),percent(r.primary_deficit)])));
    };
    select.onchange = show;
    scenario.append(make('h3','未来三年压力测试'),select,output,
      make('p','年度重定价代理 '+percent(data.refi_share)+'，取自'+data.refi_basis+'。情景假设未来存量流量调整为零，并用固定年度重定价比例估算冲击。','muted'));
    host.append(scenario);
    show();
    const sources = make('details');
    sources.append(make('summary','查阅数据、口径与公式'));
    const list = make('ul');
    for (const [title,url] of [...data.sources,['CPI 数据',data.inflation.source],['PCE 数据',data.inflation.pce_source],['市场利率 H.15',data.market_yield.source]]) {
      const item = make('li');
      item.append(link(url,title));
      list.append(item);
    }
    sources.append(make('p','债务率变化 = (有效利息成本 − 名义增长) ÷ (1 + 名义增长) × 上期债务率 + 初级赤字／GDP + 其他调整／GDP。财年 GDP 由四个季度的季调折年水平取平均。'),list);
    host.append(sources);
  }
  function renderAI(host, data) {
    const speech = data.speech;
    host.replaceChildren(make('p',speech.date+' · '+speech.speaker+' · '+speech.type,'muted'),
      make('p',speech.summary),link(speech.source,'查看沃什讲话原文'));
    const scenarios = make('div',null,'policy-metric-grid');
    for (const row of data.scenarios) {
      const box = make('article',null,'policy-metric');
      box.append(make('h4',row.name),make('p',row.mechanism),make('p',row.check),link(row.source,'讲话出处'));
      scenarios.append(box);
    }
    host.append(scenarios,make('h3','宏观 · 增长、就业与通胀'));
    for (const row of data.macro) {
      const section = make('details');
      section.append(make('summary',row.title),make('p',row.body),link(row.source,'查阅依据'));
      host.append(section);
    }
    host.append(make('h3','中观 · 行业机会与压力'));
    const picker = make('select');
    picker.setAttribute('aria-label','选择 AI 影响行业');
    const all = make('option','全部行业');
    all.value = '';
    picker.append(all);
    for (const row of data.industry) {
      const option = make('option',row.name);
      option.value = row.name;
      picker.append(option);
    }
    const industries = make('div');
    const show = () => {
      industries.replaceChildren();
      for (const row of data.industry.filter(x=>!picker.value || x.name===picker.value)) {
        const card = make('details');
        card.open = Boolean(picker.value);
        card.append(make('summary',row.name),make('p','机会 · '+row.upside),make('p','反向压力 · '+row.risk),
          make('p','验证指标 · '+row.watch),make('p','关联估值变量 · '+row.dcf),link(row.source,'行业背景与数据'));
        industries.append(card);
      }
    };
    picker.onchange = show;
    host.append(picker,industries);
    show();
    host.append(make('h3','微观 · 公司经营与现金流'),make('p',data.company));
    for (const row of data.examples) {
      const company = make('details');
      company.append(make('summary',row.name),make('p',row.period,'muted'),make('p',row.fact),
        make('p',row.check),link(row.source,'公司披露'));
      host.append(company);
    }
    const evidence = make('details');
    evidence.append(make('summary','观测资料与正式政策'));
    for (const row of data.observations) evidence.append(make('h4',row.title),make('p',row.body),link(row.source,'资料原文'));
    evidence.append(link(data.decision_source,'FOMC 会议与正式决议'));
    host.append(evidence);
  }
  for (const [id,path,render] of [['debt-topic-content','debt',renderDebt],['ai-topic-content','ai',renderAI]]) {
    const host = document.getElementById(id);
    if (host) request(path).then(data=>render(host,data)).catch(error=>host.replaceChildren(make('p',error.message)));
  }
})();
