const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../app.js'),'utf8');
const context={localStorage:{getItem:()=>''},window:{addEventListener:()=>{}}};
vm.createContext(context); vm.runInContext(source,context);
const render=context.mdToHtml;
test('report table with blank lines, bold text and following conclusion',()=>{
 const html=render('### 致命负债筛查\n\n| 指标 | 数值 | 解读 |\n\n|---|---:|---|\n\n| 净负债 | 661.13 亿元 | **关注现金流** |\n\n| ROE | 22.78% | 盈利水平 |\n\n结论：继续观察');
 assert.equal((html.match(/<th scope/g)||[]).length,3);
 assert.equal((html.match(/<td /g)||[]).length,6);
 assert.match(html,/<strong>关注现金流<\/strong>/);
 assert.match(html,/<\/table><\/div><p>结论：继续观察<\/p>/);
 assert.match(html,/class="align-right">661.13/);
});
test('optional outer pipes, escaped pipes, inline code and alignment',()=>{
 const html=render('项目 | 值\n:---: | ---:\nA\\|B | `x|y`');
 assert.match(html,/align-center">A\|B/);
 assert.match(html,/<code>x\|y<\/code>/);
});
test('plain pipes remain prose; unsafe HTML stays escaped',()=>{
 assert.equal(render('现价 | 行业 | 金融'),'<p>现价 | 行业 | 金融</p>');
 const html=render('|a|b|\n|---|---|\n|<img src=x onerror=alert(1)>|&|');
 assert.ok(!html.includes('<img'));
 assert.match(html,/&lt;img/);
});
test('multiple tables, CRLF and existing formatting',()=>{
 const table='|a|b|\r\n|---|---|\r\n|1|2|';
 const html=render('# 标题\n- 列表\n---\n'+table+'\n\n正文\n\n'+table);
 assert.equal((html.match(/<table /g)||[]).length,2);
 assert.match(html,/<ul><li>列表<\/li><\/ul><hr>/);
});

test('adjacent tables remain separate',()=>{
 const table='|a|b|\n|---|---|\n|1|2|';
 assert.equal((render(table+'\n\n'+table).match(/<table /g)||[]).length,2);
});

test('expert payload includes flat financial data and computed valuation',()=>{
 vm.runInContext('CURRENT={data:{name:"样例公司",code:"600519",sector:"消费",roe:30,fcf:700,pb:5,dividend_yield:2},valuation:{model:"DUAL",scenarios:{p50:100,p10:50,p90:150,margin_of_safety_p50:25}}}',context);
 const stock=context.expertStockContext();
 assert.equal(stock.basic.name,'样例公司');
 assert.equal(stock.financials.roe,30);
 assert.equal(stock.financials.div_yield,2);
 assert.equal(stock.valuation.upside,25);
 assert.equal(stock.valuation.p50,100);
});

test('parameter form keeps years/runs in native units and filters model fields',()=>{
 const html=context.paramForm('dcf',{base_growth_mean:.12,base_growth_std:.05,wacc_mean:.09,wacc_std:.015,terminal_growth_range:[.005,.03],stage1_years:5,runs:10000},'DCF');
 assert.match(html,/id="dcf-stage1_years" value="5"/);
 assert.match(html,/id="dcf-mc_runs" value="10000"/);
 assert.match(html,/id="dcf-base_growth_mean" value="12"/);
 assert.ok(!html.includes('id="dcf-cost_equity_mean"'));
 assert.ok(!html.includes('value="NaN"'));
});
