const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Element{constructor(tag){this.tag=tag;this.children=[];this.textContent='';}append(...items){this.children.push(...items);}}
const text=n=>n.textContent+' '+n.children.map(text).join(' '),walk=n=>[n,...n.children.flatMap(walk)];
function render(report){const c={window:{},URL,document:{createElement:tag=>new Element(tag)}};vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../research.js'),'utf8'),c);const root=new Element('div');c.window.renderEvidenceCards(root,report);return{root,text:text(root),nodes:walk(root)};}
test('source status displays institution, date, full PDF pages and analysis limits',()=>{
 const r=render({source_coverage:{items:[{provider:'QA institution',title:'QA report',published_at:'2026-05-13',status:'完整PDF已取得；分析按需节选',pages_total:6,pages_parsed:6,source:'https://example.com/report.pdf',publication_note:'网页日期与封面日期不同',research_scope:'历史行业研究'}]}});
 assert.match(r.text,/QA institution.*2026-05-13.*完整PDF已取得.*PDF 6 页，文字提取 6 页.*历史行业研究.*日期不同/);
});
test('restricted channels remain visibly unconnected and links cannot execute script',()=>{
 const r=render({source_coverage:{items:[],access_requirements:[{provider:'QA paid',status:'需要授权；未接入',source:'javascript:bad()',note:'仅目录，不是全文'},{provider:'QA API',status:'Token待核对',source:'https://example.com/guide'}]}});
 assert.match(r.text,/需要登录、付费或授权的渠道（未接入）/);assert.match(r.text,/仅目录，不是全文/);assert.equal(r.nodes.filter(x=>x.tag==='a').length,1);assert.equal(r.nodes.find(x=>x.tag==='a').href,'https://example.com/guide');
});
test('evidence cards preserve original language, institution and exact PDF page anchor',()=>{
 const report={evidence_cards:[{id:'QA',provider:'QA institution',title:'QA report',published_at:'2026-05-13',pdf_page:2,excerpt:'Original opinion <script>not executable</script>',source:'https://example.com/file.pdf'}]},before=JSON.stringify(report),r=render(report);
 assert.match(r.text,/QA institution.*PDF 第 2 页/);assert.equal(r.nodes.find(x=>x.tag==='blockquote').textContent,report.evidence_cards[0].excerpt);assert.equal(r.nodes.find(x=>x.tag==='a').href,'https://example.com/file.pdf#page=2');assert.equal(JSON.stringify(report),before);
});
test('legacy evidence without publisher or coverage still renders with no added fake metadata',()=>{
 const r=render({evidence_cards:[{title:'旧报告',excerpt:'旧摘录',source:'https://example.com/old'}]});assert.match(r.text,/旧报告 · 日期待核对/);assert.doesNotMatch(r.text,/undefined|完整PDF已取得/);
});
