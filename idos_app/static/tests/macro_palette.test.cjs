const {test}=require('node:test');
const assert=require('node:assert/strict');
const view=require('../macro-dashboard.js');

test('moved macro matrix keeps signed values and zero with direction-only colours',()=>{
  const html=view.transmissionHtml({betas:{银行:{gdp:.8,cpi:-.2,rate:1.2,fx:0}}});
  for(const value of ['+0.80','-0.20','+1.20','0.00'])assert.ok(html.includes(value));
  assert.equal(view.betaClass(.8),'macro-positive');
  assert.equal(view.betaClass(-.2),'macro-negative');
  assert.equal(view.betaClass(0),'macro-zero');
  assert.ok(html.includes('蓝色')&&html.includes('紫色'));
  assert.ok(html.includes('不能直接解释为受益或受损'));
  assert.ok(html.includes('未经历史回归'));
  assert.doesNotMatch(html,/红=受益|绿=受损/);
});

test('observations preserve actual zero, release dates, provenance and missing values',()=>{
  const html=view.observationsHtml({snapshot:{中国:{CPI:0,GDP:null}},as_of:'2026-10-20',field_provenance:{'china.cpi':{source:'https://example.org/official',observation_period:'2026-09',published_at:'2026-10-15',status:'retrieved_unverified'}},clock:[]});
  for(const text of ['0.00','未取得','2026-09','2026-10-15','尚未独立核验'])assert.ok(html.includes(text));
  assert.doesNotMatch(html,/NaN|undefined/);
});

test('conditional mapping discloses unvalidated rules and escapes untrusted text',()=>{
  const html=view.scenarioHtml({inputs:{gdp_delta:-1,cpi_delta:0,rate_bp:0,fx_pct:1},industry_impacts:[{industry:'<script>bad</script>',impact:-.5,contribution:{gdp:-.5}}],stock:{name:'<img onerror=bad>',impact_pct:0,matched:'测试'},cross_asset:[]});
  assert.ok(html.includes('-0.50'));
  assert.ok(html.includes('不是')||html.includes('不能解释为未来12个月收益率预测'));
  assert.ok(html.includes('未经收益回测'));
  assert.doesNotMatch(html,/<script>|<img /);
});
