const {test}=require('node:test');
const assert=require('node:assert/strict');
const view=require('../macro-view.js');
const dashboard=require('../macro-dashboard.js');
const clock=(growth=0,inflation=0)=>({region:'中国',growth_change_pp:growth,inflation_change_pp:inflation,phase_label:'增长横盘／通胀横盘',trend_evidence:{gdp:{status:'available',method:'相邻季度累计同比比较',rows:[{period:'2026Q1'},{period:'2026Q2'}]},cpi:{status:'available',method:'相邻三个月均值',rows:[{period:'2026-04'},{period:'2026-09'}]}}});

test('clock retains actual zero at origin and discloses the descriptive neutral band and dated windows',()=>{
 const html=dashboard.clockChartHtml(clock());
 assert.match(html,/data-clock-valid="true"/);assert.match(html,/data-clock-point/);assert.match(html,/left:50%;top:50%/);
 for(const text of ['±0.1个百分点','并非统计显著性','2026Q1','2026Q2','2026-04','2026-09'])assert.ok(html.includes(text));
});

test('clock keeps saved levels distinct from momentum and labels China and US GDP definitions',()=>{
 const cn={...clock(-.2,-.1),growth:4.6,inflation:.9},us={...clock(-.2,-.1),region:'美国',growth:2.2,inflation:3.74};
 const chinese=dashboard.clockChartHtml(cn),american=dashboard.clockChartHtml(us);
 assert.match(chinese,/保存水平 · GDP累计同比 <b>4\.60%<\/b> · 2026Q2/);
 assert.match(american,/实际GDP季度环比折年率 <b>2\.20%/);
 assert.match(american,/CPI同比 <b>3\.74%<\/b> · 2026-09（窗口末月）/);
 const missing=dashboard.clockChartHtml(clock());assert.match(missing,/CPI同比 <b>未取得<\/b>/);assert.doesNotMatch(missing,/保存水平[^<]*<b>0\.00%/);
});

test('a missing or stale clock axis never yields a position, NaN geometry or a fabricated zero',()=>{
 const cases=[clock(NaN,.2),clock('0',.2),clock(.2,Infinity),clock(.2,.2),clock(.2,.2),clock(Number.MAX_VALUE,.2)];
 cases[3].trend_evidence.gdp={status:'stale_cache',reason:'观察期过旧'};cases[4].trend_evidence.cpi={status:'unavailable',reason:'缺少历史'};
 for(const item of cases){const html=dashboard.clockChartHtml(item);assert.match(html,/data-clock-valid="false"/);assert.doesNotMatch(html,/data-clock-point(?:\s|>)/);assert.doesNotMatch(html,/NaN|Infinity/);assert.match(html,/未取得有效值/);}
});

test('US clock shows September yoy window and October mom reading with explicit missing base',()=>{
 const c={...clock(1.2,-.36),region:'美国',growth_basis:'实际GDP季调环比折年率',inflation_basis:'总体CPI未季调同比',
   phase_label:'CPI同比／环比动量分化',inflation_mom_key:'mom',
   inflation_yoy_gap:{reason:'2026-10 总体 CPI 同比官方未发布，缺少 2025-10 基期指数'},
   observations:[{label:'总体CPI季调环比',value:.351,digits:1,period:'2026-10',previous_value:.613,previous_period:'2026-09'}]};
 c.trend_evidence.mom={status:'available',change_pp:.42,previous_mean:.04,recent_mean:.47,rows:[{period:'2026-10',value:.351}]};
 const html=dashboard.clockChartHtml(c);
 assert.match(html,/纵轴 · 总体CPI未季调同比动量（百分点） · 截至 2026-09/);
 assert.match(html,/横轴 · 实际GDP季调环比折年率变化/);
 assert.match(html,/总体CPI季调环比<\/span>\s*<b>0\.4%/);
 assert.match(html,/官方未发布，缺少 2025-10 基期指数/);
 assert.match(html,/CPI环比动量截至 2026-10 <b>\+0\.42 个百分点/);
});

test('clock labels near the upper edge move below the point and comparison keeps national definitions separate',()=>{
 const html=dashboard.clockChartHtml(clock(.1,1));assert.match(html,/data-clock-label-position="below"/);
 const both=dashboard.clocksHtml({clock:[clock(),{...clock(),region:'美国'}]});
 assert.equal((both.match(/class="macro-clock-figure/g)||[]).length,2);assert.match(both,/各自口径并排观察，不比较点的远近/);
});

test('untrusted clock labels and source strings stay escaped',()=>{
 const c=clock(.1,.2);c.region='<img src=x>';c.trend_evidence.gdp.source='javascript:alert(1)';c.trend_evidence.cpi.method='<script>bad</script>';
 const html=dashboard.clockChartHtml(c);assert.match(html,/&lt;img/);assert.match(html,/&lt;script&gt;/);assert.doesNotMatch(html,/<img |<script>|href="javascript:/);
});

test('trend rows keep observed zero ahead of a same-period forecast and reject invalid dates',()=>{
 const input={frequency:'monthly',input_rows:[{period:'2026-01',value:0},{period:'2026-02',value:null}],path:[{period:'2026-01',value:7},{period:'2026-03',value:1},{period:'2026-13',value:1}]};
 const before=JSON.stringify(input),rows=view.trendRows(input);assert.equal(rows.length,3);assert.equal(rows[0].value,0);assert.equal(rows[0].forecast,false);assert.equal(rows[2].forecast,true);assert.equal(JSON.stringify(input),before);
});

test('trend paths split at missing periods and bridge only an adjacent observed-to-forecast boundary',()=>{
 const html=view.trendChartHtml({name:'GDP',frequency:'quarterly',input_rows:[{period:'2026Q1',value:0},{period:'2026Q3',value:1}],path:[{period:'2026Q4',value:2},{period:'2027Q2',value:3}]});
 assert.equal((html.match(/class="macro-chart-actual"/g)||[]).length,2);
 assert.equal((html.match(/class="macro-chart-forecast"/g)||[]).length,2);
 assert.match(html,/预测从 2026Q4 起/);assert.match(html,/0\.00%，保存版本中的观察值/);assert.doesNotMatch(html,/NaN|Infinity|置信区间/);
});

test('empty trends disclose a gap rather than generating an invented zero path',()=>{
 const html=view.trendChartHtml({frequency:'monthly',input_rows:[{period:'2026-01',value:null}],path:[]});
 assert.match(html,/没有可绘制/);assert.doesNotMatch(html,/<svg|<path|<circle/);
});

test('annual institution chart uses independent finite points and does not copy a missing future year',()=>{
 const series={id:'us_cpi'},outlook={rows:[{series_id:'us_cpi',target_year:2026,institution:'机构A',value:3.6,published_at:'2026-10-13'},{series_id:'us_cpi',target_year:2027,institution:'机构A',value:2.8,published_at:'2026-10-13'},{series_id:'cn_cpi',target_year:2028,institution:'另一国家',value:9}]};
 const html=view.annualChartHtml(series,outlook,2026);assert.equal((html.match(/<circle /g)||[]).length,2);assert.doesNotMatch(html,/<path|另一国家|9\.00%/);assert.match(html,/2028年/);assert.match(html,/未收录可比机构值/);assert.match(html,/机构A · 2026-10-13/);
});

test('error comparison includes zero RMSE, excludes impossible negative values and states paired-sample limits',()=>{
 const html=view.errorChartHtml({frequency:'monthly',validation:[{horizon:1,points:3,rmse_model:0,rmse_naive:.4},{horizon:2,points:3,rmse_model:-1,rmse_naive:.5},{horizon:4,points:2,rmse_model:.2,rmse_naive:.5}]});
 assert.match(html,/1个月/);assert.match(html,/0\.00/);assert.doesNotMatch(html,/>2个月|>4个月|width:-/);assert.match(html,/配对样本/);
});
