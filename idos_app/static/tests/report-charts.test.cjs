const {test}=require('node:test');
const assert=require('node:assert/strict');
const charts=require('../report-charts.js');
const scenario=(key,value)=>({key,value,status:'ok'});
const valuation=()=>({currency:'CNY',quote_currency:'HKD',price:130.7,price_comparable:false,models:[
 {model:'DCF',scenarios:[scenario('bear',80),scenario('base',100),scenario('bull',140),scenario('tail',30)]},
 {model:'PB',scenarios:[scenario('base',0)]},
 {model:'PE',currency:'USD',scenarios:[scenario('base',10)]},
 {model:'PEG',scenarios:[{key:'base',value:null,status:'missing'}]}
]});
const quality=(unit='元')=>({cards:[{inputs:[
 {key:'net_income_consolidated',value:100,currency:'CNY',period:'2025',unit},
 {key:'ocf',value:140,currency:'CNY',period:'2025',unit},
 {key:'capex',value:30,currency:'CNY',period:'2025',unit}
]}]});

test('scenario overrides cannot put other-currency values on the original currency axis',()=>{
 const data=valuation();data.models[0].scenarios[1].currency='USD';
 const rows=charts.scenarioRows(data);
 assert.equal(rows[0].scenarios.some(s=>s.key==='base'),false);
 const ddm={currency:'HKD',quote_currency:'HKD',price:100,price_comparable:true,
   models:[{model:'DDM',currency:'HKD',scenarios:[{...scenario('base',90),currency:'HKD'}]}]};
 assert.match(charts.scenarioHtml(ddm),/90 HKD\/股/);
 assert.match(charts.scenarioHtml(ddm),/class="rc-price"/);
});

test('scenario comparison retains real zero and pressure, excludes other currencies and missing values',()=>{
 const data=valuation(),before=JSON.stringify(data),rows=charts.scenarioRows(data),html=charts.scenarioHtml(data,350);
 assert.deepEqual(rows.map(r=>r.model),['DCF','PB']);assert.equal(rows[1].scenarios[0].value,0);
 assert.match(html,/class="rc-tail"/);assert.match(html,/不是置信区间/);assert.match(html,/viewBox="0 0 350 /);
 assert.match(html,/<span class="rc-base-value">基准 100 CNY\/股<\/span>/);assert.match(html,/<span class="rc-base-value">基准 0 CNY\/股<\/span>/);
 assert.equal(JSON.stringify(data),before);
});

test('a market-price line requires explicit comparability and equal currencies',()=>{
 for(const data of [valuation(),{...valuation(),price_comparable:true},{...valuation(),quote_currency:'CNY'}]){
  assert.equal(charts.comparablePrice(data),null);assert.doesNotMatch(charts.scenarioHtml(data),/class="rc-price"/);
 }
 const comparable={...valuation(),quote_currency:'CNY',price_comparable:true};
 assert.equal(charts.comparablePrice(comparable),130.7);assert.match(charts.scenarioHtml(comparable),/class="rc-price"/);
});

test('untrusted labels and unavailable monetary currencies cannot become executable chart markup',()=>{
 const data=valuation();data.models[0].model='<img src=x onerror=alert(1)>';
 const html=charts.scenarioHtml(data);assert.doesNotMatch(html,/<img /);assert.match(html,/&lt;img/);
 assert.doesNotMatch(charts.sensitivityHtml({sensitivity:[{delta:1}]},null),/<svg/);
 assert.doesNotMatch(charts.cashflowHtml({forecast_cashflows:[{year:1,cashflow:10,present_value:9}]},null),/<svg/);
});

test('sensitivity charts preserve sign and identify unequal shock sizes instead of claiming elasticity',()=>{
 const model={model:'DCF',sensitivity:[{parameter:'growth',change:'+1个百分点',delta:2,value:102},{parameter:'wacc',change:'+1个百分点',delta:-3,value:97}]};
 const html=charts.sensitivityHtml(model,'CNY',350);
 assert.match(html,/class="rc-up"/);assert.match(html,/class="rc-down"/);assert.match(html,/不是统一标准化弹性/);assert.match(html,/viewBox="0 0 350 /);
});

test('narrow DCF cashflow charts keep all bars but thin year labels and do not invent terminal shares',()=>{
 const model={forecast_cashflows:Array.from({length:10},(_,i)=>({year:i+1,cashflow:100+i*10,present_value:90+i*7})),terminal_share:1.2};
 const html=charts.cashflowHtml(model,'CNY',300);
 assert.equal((html.match(/<rect /g)||[]).length,20);assert.ok((html.match(/class="rc-tick" text-anchor="(?:start|middle|end)">第/g)||[]).length<=4);
 assert.doesNotMatch(html,/class="rc-terminal"/);assert.match(html,/并非已发生/);assert.match(html,/未转换为亿元/);
});

test('financial charts require an explicit common period, currency and verified amount unit',()=>{
 const data=quality(),before=JSON.stringify(data);assert.equal(charts.financialData(data).rows.length,3);assert.match(charts.financialHtml(data),/<svg/);assert.equal(JSON.stringify(data),before);
 for(const unit of ['原接口金额单位（未声明缩放）','未知单位','待核验','单位未确认']){
  const q=quality(unit),html=charts.financialHtml(q);assert.equal(charts.financialData(q).rows,undefined);assert.doesNotMatch(html,/<svg/);assert.match(html,/单位或缩放尚未确认/);assert.match(html,/查看待核验输入/);assert.match(html,/140/);
 }
 const mixed=quality();mixed.cards[0].inputs[1].currency='USD';assert.doesNotMatch(charts.financialHtml(mixed),/<svg/);
 const missing=quality();delete missing.cards[0].inputs[0].unit;assert.doesNotMatch(charts.financialHtml(missing),/<svg/);
});
