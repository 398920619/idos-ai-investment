const test=require('node:test');
const assert=require('node:assert/strict');
const view=require('../macro-view.js');

test('switches 4/8/12 period windows and horizons without changing saved forecasts',()=>{
  const series={id:'cn_cpi',country:'中国',name:'中国CPI同比',metric:'CPI',frequency:'monthly',last_observation:'2026-12',
    validation:[1,2].map(horizon=>({horizon,details:Array.from({length:12},(_,i)=>({
      training_last_period:new Date(Date.UTC(2026,i-horizon,1)).toISOString().slice(0,7),
      target_period:new Date(Date.UTC(2026,i,1)).toISOString().slice(0,7),actual:0,forecast:i<8?0:horizon*2,naive:1,
      replay_forecast:1,replay_method:'naive'}))}))};
  const before=JSON.stringify(series);
  const buttons=[4,8,12].map(n=>({dataset:{auditWindow:String(n)},setAttribute(k,v){this[k]=v;},addEventListener(k,v){this[k]=v;}}));
  const select={value:'1',addEventListener(k,v){this[k]=v;}},output={};
  const widget={querySelector:key=>key==='[data-audit-horizon]'?select:output,querySelectorAll:()=>buttons};
  const container={querySelector:key=>key==='[data-macro-audit]'?widget:null,querySelectorAll:()=>[]};
  view.render(container,{display_year:2026,series:[series]},{});
  assert.match(container.innerHTML,/近 4 期[\s\S]*近 8 期[\s\S]*近 12 期/);
  assert.match(container.innerHTML,/胜过上期不变 8 \/ 12 期/);
  assert.match(container.innerHTML,/不调用 AI，不产生费用/);
  buttons[0].click();
  assert.match(output.innerHTML,/2026-09 至 2026-12/);
  assert.match(output.innerHTML,/2.00<\/strong><small>胜过上期不变 0 \/ 4 期/);
  assert.match(output.innerHTML,/胜过AR 4 \/ 4 期/);
  assert.match(output.innerHTML,/逐期选法回放/);
  assert.equal(buttons[0]['aria-pressed'],'true');
  buttons[1].click();
  assert.match(output.innerHTML,/1.41<\/strong><small>胜过上期不变 4 \/ 8 期/);
  select.value='2';select.change();
  assert.match(output.innerHTML,/2.83<\/strong><small>胜过上期不变 4 \/ 8 期/);
  buttons[2].click();
  assert.match(output.innerHTML,/胜过上期不变 8 \/ 12 期/);
  assert.equal(buttons[0]['aria-pressed'],'false');
  assert.equal(JSON.stringify(series),before);
});

test('review does not fill a missing quarter, score a tie as a win, or fabricate an older replay',()=>{
  const details=['2025Q3','2025Q4','2026Q1','2026Q2','2026Q3'].map((start,i)=>({training_last_period:start,
    target_period:['2025Q4','2026Q1','2026Q2','2026Q3','2026Q4'][i],actual:1,forecast:0,naive:2}));
  details[2].actual=null;details[3].training_last_period='2026Q1';
  const html=view.reviewWindow({frequency:'quarterly',last_observation:'2026Q4',validation:[{horizon:1,details}]},1,4);
  assert.match(html,/近 4 期中有 2 组可比数据/);
  assert.match(html,/胜过上期不变 0 \/ 2 期/);
  assert.match(html,/本窗口没有完整回放记录/);
  assert.doesNotMatch(html,/逐期选法回放|2025Q3/);
});

test('method card explains historical bias, horizon choice and replay limits',()=>{
  const series={id:'cn_gdp',name:'中国GDP累计同比',country:'中国',metric:'GDP',basis:'Q4累计同比',frequency:'quarterly',
    last_observation:'2026Q3',current_year:[],annual:[],method:'逐期选法',
    path:[{period:'2026Q4',horizon:1,value:4.6,status:'current_estimate',status_label:'当期估计',method_label:'上期增速不变',
      selected_model:'naive',selection_reason:'同跨度 AR 未胜出',raw_forecast:5.35,naive_forecast:4.60}],
    validation:[{horizon:1,points:12,rmse_model:.771,rmse_naive:.204,rmse_replay:.454,bias_model:.753,
      selected_model:'naive',high_count:12,low_count:0,beat_naive:false,details:[{training_last_period:'2026Q2',
      target_period:'2026Q3',forecast:5.4,naive:4.7,replay_forecast:4.7,actual:4.6,selection_last_target:'2026Q2'}]}]};
  const before=JSON.stringify(series);
  const html=view.renderSaved({display_year:2026,model_version:'sample-v2',series:[series]});
  for(const text of ['2026Q4 统计对照 4.60%','上期增速不变','AR 平均偏差 0.75','偏高 12 期','逐期选法回放 0.45',
    '没有胜过始终沿用上期增速','5.35 / 4.60','提前 1 个季度','选法样本截至','sample-v2'])assert.ok(html.includes(text),text);
  assert.equal(JSON.stringify(series),before);
});

test('missing base stays a dated gap and the next forecast shows its real horizon',()=>{
  const s={id:'us_cpi',country:'美国',metric:'CPI',name:'美国CPI同比',frequency:'monthly',last_observation:'2026-09',
    current_year:[{period:'2026-10',value:null,status:'unavailable',status_label:'缺少2025-10基期'}],
    path:[{period:'2026-11',horizon:2,value:3.1,selected_model:'ar1',method_label:'阻尼 AR(1)'}],
    validation:[{horizon:1,points:12,bias_model:9},{horizon:2,points:12,bias_model:.04}]};
  const html=view.renderSaved({display_year:2026,series:[s]},{},{},{country:'美国',metric:'CPI'});
  assert.match(html,/2026-11 统计对照 3.10%/);
  assert.match(html,/提前 2 个月/);
  assert.match(html,/AR 平均偏差 0.04/);
  assert.match(html,/2026-10<\/h4><strong>—<\/strong><small>缺少2025-10基期/);
  assert.doesNotMatch(html,/AR 平均偏差 9.00/);
});

test('macro reader keeps dates, actual versus forecast, three annual years and disclosed gaps',()=>{
  const series={name:'中国GDP累计同比',basis:'Q4累计同比即全年',frequency:'quarterly',data_status:'live',last_observation:'2026Q3',
    current_year:[{period:'2026Q3',value:5,status:'observed',status_label:'已取得公布值'},{period:'2026Q4',value:4.8,status:'current_estimate',status_label:'当期估计'}],
    annual:[{year:2026,value:4.8,basis:'Q4累计同比'},{year:2027,value:4.5,basis:'Q4累计同比'},{year:2028,value:null,basis:'缺少可比水平'}],
    path:[{period:'2026Q4',horizon:1,value:4.8,status:'current_estimate',status_label:'当期估计',validation_points:12,validation_rmse:.5}],
    validation:[{horizon:1,points:12,rmse_model:.5,rmse_naive:.4,beat_naive:false}],limitations:['不平均累计同比']};
  const html=view.renderSaved({display_year:2026,series:[series],history:[],realized_evaluation:{point_count:0,note:'首见不等于官方初值'},history_comparison:{}},{enabled:true,running:false,next_run_at:'2026-10-20T06:00:00Z'});
  for(const text of ['2026Q3','2026Q4','2026年','2027年','2028年','已取得公布值','当期估计','未优于不变基线','首见不等于官方初值','不平均累计同比','缺少可比水平'])assert.ok(html.includes(text),text);
});

test('future annual chart leads the reader and source projections stay separate from statistical baseline',()=>{
  const series={id:'cn_gdp',name:'中国GDP累计同比',country:'中国',metric:'GDP',frequency:'quarterly',annual:[{year:2026,value:5.35},{year:2027,value:6.15},{year:2028,value:6.22}],path:[{period:'2027Q1',value:5.9}],validation:[]};
  const publicOutlook={rows:[{series_id:'cn_gdp',target_year:2027,institution:'IMF',value:4,published_at:'2026-10-13',source_url:'https://www.imf.org/source.pdf',basis:'全年实际GDP同比'}]};
  const html=view.renderSaved({display_year:2026,series:[series],history:[]},{},publicOutlook);
  assert.ok(html.indexOf('data-chart="annual-reference"')<html.indexOf('data-chart="macro-trend"'));
  assert.ok(html.includes('2026—2028 年机构展望'));
  assert.ok(html.includes('2027年年度展望'));
  assert.ok(html.includes('IMF 4.00%'));
  assert.ok(html.includes('6.15%'));
  assert.ok(html.includes('非主判断'));
  assert.ok(html.includes('本版未收录该年可核对的机构原始预测'));
  assert.ok(html.includes('data-macro-panel="validation" hidden'));
  assert.ok(html.includes('data-macro-panel="revisions" hidden'));
  assert.ok(html.includes('预测跨度不是未来年份'));
});

test('country and indicator selection does not mix China and US annual values',()=>{
  const result={display_year:2026,series:[{id:'cn_gdp',name:'中国GDP',country:'中国',metric:'GDP',annual:[{year:2026,value:5.35}]},{id:'us_gdp',name:'美国GDP',country:'美国',metric:'GDP',annual:[{year:2026,value:2.3}]}]};
  const html=view.renderSaved(result,{}, {},{country:'美国',metric:'GDP'});
  assert.ok(html.includes('2.30%'));
  assert.ok(!html.includes('5.35%'));
  assert.ok(html.includes('<option selected>美国</option>'));
});

test('macro reader escapes source/model text and never creates invented probability labels',()=>{
  const html=view.renderSeries({name:'<script>alert(1)</script>',basis:'<img src=x onerror=alert(1)>',frequency:'quarterly',source:'<svg onload=alert(1)>',limitations:['<b>gap</b>'],current_year:[],annual:[],path:[],validation:[]});
  assert.ok(html.includes('&lt;script&gt;'));
  assert.doesNotMatch(html,/<script>|<img |<svg /);
  assert.doesNotMatch(html,/95%置信区间|80%置信区间/);
});

test('annual chart follows the selected title and dated numerical details remain available',()=>{
  const years=[2026,2027,2028];
  const series={id:'cn_gdp',name:'中国GDP',basis:'独立口径说明',last_observation:'2026Q3',annual:years.map(year=>({year,value:4.5})),validation:[{horizon:1,points:5,beat_naive:false}]};
  const outlook={checked_at:'2026-10-20',catalog_version:'本版目录',rows:years.map((year,i)=>({series_id:'cn_gdp',target_year:year,institution:'机构'+year,value:4+i/10,published_at:'2026-10-13',basis:'全年实际GDP同比'}))};
  const html=view.renderSaved({display_year:2026,generated_at:'2026-10-20T01:00:00Z',series:[series]}, {},outlook);
  assert.match(html,/<h2 class="macro-selected-name">中国GDP<\/h2><section data-macro-panel="outlook"><div class="macro-visual-summary"><figure[^>]*data-chart="annual-reference"/);
  assert.ok(html.includes('<details class="macro-year-details"><summary>逐年数值、来源与统计对照</summary>'));
  const context=html.match(/<details class="macro-context">([\s\S]*?)<\/details>/);
  assert.ok(context,'口径与统计摘要默认折叠');
  for(const text of ['独立口径说明','统计输入截止 2026Q3','1个受测期限中，1个未优于'])assert.ok(context[1].includes(text),text);
  assert.ok(html.indexOf('data-target-year="2028"')<html.indexOf('<details class="macro-context">'));
  assert.equal((html.match(/IDOS主判断：尚未建立/g)||[]).length,1);
  const cards=[...view.annualCards(series,outlook,2026).matchAll(/<section class="macro-year"[^>]*>([\s\S]*?)<\/section>/g)];
  assert.equal(cards.length,3);
  cards.forEach((card,i)=>{
    const visible=card[1].replace(/<details\b[^>]*>[\s\S]*?<\/details>/g,'');
    for(const text of [String(years[i])+'年','机构'+years[i],(4+i/10).toFixed(2)+'%','机构预测 · 发布 2026-10-13','本机统计对照 · 非主判断'])assert.ok(visible.includes(text),text);
  });
  assert.ok(html.includes('统计计算生成 2026/10/20 09:00:00'));
  for(const panel of ['periods','validation','revisions'])assert.ok(html.includes('data-macro-panel="'+panel+'" hidden'));
});

test('all country and GDP/CPI selections keep their own annual reference and baseline',()=>{
  const series=[['cn_gdp','中国','GDP',5.31],['cn_cpi','中国','CPI',1.32],['us_gdp','美国','GDP',2.33],['us_cpi','美国','CPI',3.34]].map(([id,country,metric,value])=>({id,country,metric,name:country+metric,annual:[{year:2026,value}]}));
  const outlook={rows:series.map((s,i)=>({series_id:s.id,target_year:2026,institution:'机构 '+s.id,value:i+.51,published_at:'2026-10-13'}))};
  for(const selected of series){
    const html=view.renderSaved({display_year:2026,series}, {},outlook,{country:selected.country,metric:selected.metric});
    assert.ok(html.includes('>'+selected.country+selected.metric+'</h2>'));
    assert.ok(html.includes(selected.annual[0].value.toFixed(2)+'%'));
    assert.ok(html.includes('机构 '+selected.id));
    for(const other of series.filter(s=>s!==selected)){
      assert.ok(!html.includes(other.annual[0].value.toFixed(2)+'%'));
      assert.ok(!html.includes('机构 '+other.id));
    }
  }
});

test('compact annual content escapes attribution and rejects executable source links',()=>{
  const series={id:'cn_gdp',name:'<img src=x>',basis:'<svg onload=bad>',annual:[{year:2026,value:4,note:'<script>bad</script>'}]};
  const outlook={rows:[{series_id:'cn_gdp',target_year:2026,institution:'<img onerror=bad>',value:4,published_at:'<script>date</script>',source_url:'javascript:alert(1)',basis:'<svg>basis</svg>'}]};
  const html=view.renderSaved({display_year:2026,series:[series]}, {},outlook);
  for(const text of ['&lt;img','&lt;svg','&lt;script&gt;'])assert.ok(html.includes(text));
  assert.doesNotMatch(html,/<script>|<img |<svg\s+onload|href="javascript:/);
});

test('reader interactions retain four tabs and country/metric repainting',()=>{
  const result={display_year:2026,series:[['中国','GDP'],['中国','CPI'],['美国','GDP'],['美国','CPI']].map(([country,metric])=>({id:country+metric,country,metric,name:country+metric,annual:[]}))};
  let markup='';
  const elements={},tabs=['outlook','periods','validation','revisions'].map(tab=>({dataset:{macroTab:tab},setAttribute(name,value){this[name]=value;},addEventListener(event,handler){this[event]=handler;}}));
  const panels=tabs.map(tab=>({dataset:{macroPanel:tab.dataset.macroTab},hidden:tab.dataset.macroTab!=='outlook'}));
  const container={
    set innerHTML(value){markup=value;for(const selector of ['[data-macro-country]','[data-macro-metric]'])elements[selector]={addEventListener(event,handler){this[event]=handler;}};},
    get innerHTML(){return markup;},
    querySelector(selector){return elements[selector];},
    querySelectorAll(selector){return selector==='[data-macro-tab]'?tabs:selector==='[data-macro-panel]'?panels:[];}
  };
  view.render(container,result,{});
  for(const tab of tabs){
    tab.click();
    for(const panel of panels)assert.equal(panel.hidden,panel.dataset.macroPanel!==tab.dataset.macroTab);
    for(const button of tabs)assert.equal(button['aria-pressed'],String(button===tab));
  }
  elements['[data-macro-country]'].change({target:{value:'美国'}});
  assert.ok(markup.includes('>美国GDP</h2>'));
  elements['[data-macro-metric]'].change({target:{value:'CPI'}});
  assert.ok(markup.includes('>美国CPI</h2>'));
  elements['[data-macro-country]'].change({target:{value:'中国'}});
  assert.ok(markup.includes('>中国GDP</h2>'));
});

test('validation explanation matches monthly CPI and quarterly GDP horizons',()=>{
  const monthly=view.validationHtml({frequency:'monthly',validation:[{horizon:1,points:3}]});
  assert.ok(monthly.includes('“1个月”表示在历史的每个起点预测下个月'));
  assert.ok(monthly.includes('<td>1个月</td>'));
  assert.ok(!monthly.includes('下一季度'));
  const quarterly=view.validationHtml({frequency:'quarterly',validation:[{horizon:1,points:3}]});
  assert.ok(quarterly.includes('“1个季度”表示在历史的每个起点预测下一季度'));
  assert.ok(quarterly.includes('<td>1个季度</td>'));
  assert.ok(!quarterly.includes('预测下个月'));
});

test('current year summary preserves observed zero, beats stale forecast, and does not invent annual GDP',()=>{
 const series={id:'cn_gdp',frequency:'quarterly',basis:'累计同比',current_year:[{period:'2026Q3',value:0,status:'observed'}],path:[{period:'2026Q3',value:7,status:'forecast'},{period:'2026Q4',value:4.8,status:'forecast'}],annual:[]};
 const before=JSON.stringify(series),html=view.currentYearSummary(series,{},2026);
 assert.match(html,/2026Q1[\s\S]*缺少数值/);assert.match(html,/2026Q3[\s\S]*0.00%[\s\S]*保存观察值/);
 assert.doesNotMatch(html,/7.00%/);assert.match(html,/2026Q4[\s\S]*4.80%[\s\S]*非主判断/);
 assert.match(html,/无法计算／未保存/);assert.equal(JSON.stringify(series),before);
});

test('monthly CPI summary keeps twelve periods, annual average and institutions separate',()=>{
 const series={id:'us_cpi',frequency:'monthly',basis:'月度同比',current_year:[{period:'2026-09',value:3,status:'observed'}],annual:[{year:2026,value:2.5,status:'forecast',basis:'全年平均CPI'}]};
 const html=view.currentYearSummary(series,{rows:[{series_id:'us_cpi',target_year:2026,value:2.8,institution:'公开机构',basis:'年均CPI',published_at:'2026-10-01',source_url:'https://example.com/original'},{series_id:'us_gdp',target_year:2026,value:99,institution:'其他口径'}]},2026);
 assert.equal((html.match(/class="macro-period-card"/g)||[]).length,12);assert.match(html,/2026-12/);assert.doesNotMatch(html,/2026Q|99.00/);assert.match(html,/2.50%/);assert.match(html,/公开机构 2.80%/);
});

test('current year gaps do not copy previous-year data or treat missing status as verified',()=>{
 const html=view.currentYearSummary({id:'cn_gdp',frequency:'quarterly',current_year:[{period:'2025Q4',value:8,status:'observed'},{period:'2026Q4',value:4}],annual:[{year:2025,value:8,status:'observed'}]}, {rows:[]},2026);
 assert.doesNotMatch(html,/8.00%/);assert.match(html,/状态未记录/);assert.match(html,/未收录该年/);
});
