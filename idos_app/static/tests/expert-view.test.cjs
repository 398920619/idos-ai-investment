const test=require('node:test');const assert=require('node:assert/strict');const vm=require('node:vm');const fs=require('node:fs');const path=require('node:path');
const context=vm.createContext({window:{},URL});vm.runInContext(fs.readFileSync(path.join(__dirname,'../expert-view.js'),'utf8'),context);
test('new evidence contract exposes mechanism, counterargument and falsifier without invented scores',()=>{
 const result=context.window.renderExpertChainHtml([{claim_id:'P1',claim:'客户为什么购买',claim_type:'条件推论',mechanism:'产品改善复购',variable:'销量',counterargument:'促销可能解释增长',falsifier:'促销结束复购下降',indicator:'复购率',supporting_quote:'可定位原文',source:'年报',source_url:'https://example.com/report.pdf',targets_claim_ids:['P0']}]);
 for(const text of ['产品改善复购','促销可能解释增长','促销结束复购下降','可定位原文','P0'])assert.ok(result.includes(text));
 assert.ok(!result.includes('?%'));assert.ok(!result.includes('可信度'));
});
test('model text and unsafe source URLs remain inert',()=>{
 const result=context.window.renderExpertChainHtml([{claim:'<img src=x onerror=alert(1)>',source:'javascript:alert(1)',source_url:'javascript:alert(1)',supporting_quote:'<script>evil()</script>'}]);
 assert.ok(!result.includes('<img'));assert.ok(!result.includes('<script>'));assert.ok(!result.includes('href="javascript:'));assert.ok(result.includes('&lt;img'));
});
test('paired debate targets actual claim ids and exposes unreviewed and orphaned claims',()=>{
 const result=context.window.renderExpertDebateHtml({research_bull:{evidence_chain:[{claim_id:'P1',claim:'海外增长'},{claim_id:'F1',claim:'现金回收'}]},research_bear:{evidence_chain:[{claim:'竞争反应',targets_claim_ids:['P1']},{claim:'其他版本',targets_claim_ids:['OLD']}]} });
 assert.ok(result.includes('有 1 条针对性质询'));assert.ok(result.includes('尚无针对性质询'));assert.ok(result.includes('尚未匹配到当前论点'));assert.ok(result.indexOf('竞争反应')<result.indexOf('现金回收'));assert.ok(result.includes('其他版本'));
});
