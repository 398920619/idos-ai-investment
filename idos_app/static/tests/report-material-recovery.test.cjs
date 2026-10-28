const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
class Node {
 constructor(tag){this.tagName=tag;this.children=[];this.isConnected=true;this.disabled=false;this._text='';}
 set textContent(value){this._text=String(value);this.children=[];}get textContent(){return this._text+this.children.map(n=>n.textContent).join(' ');}
 append(...nodes){this.children.push(...nodes);}prepend(...nodes){this.children.unshift(...nodes);}setAttribute(){}
 all(){return [this,...this.children.flatMap(n=>n.all())];}
}
test('missing source material explains the failure and retries collection using the same frozen pack',async()=>{
 const calls=[],received=[],context={window:{},URLSearchParams,document:{createElement:tag=>new Node(tag)},fetch:async(url,options)=>{calls.push({url,body:JSON.parse(options.body)});return {ok:true,json:async()=>({version:'new'})};}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../report-controls.js'),'utf8'),context);
 const root=new Node('div');context.window.renderReportControls(root,{research_pack_id:'pack-tencent',ai:{generation_status:'needs_materials',reason:'正文采集失败'},collection:{failures:[{source:'腾讯年报',reason:'公开来源连接超时'}],_request:{assumptions:{growth:.08}}}}, {api:'',code:'00700',isCurrent:()=>true,onReport:r=>received.push(r)});
 assert.match(root.textContent,/研究尚未生成/);assert.match(root.textContent,/腾讯年报：公开来源连接超时/);
 const retry=root.all().find(n=>n.tagName==='button'&&n.textContent.startsWith('重新采集'));
 retry.onclick();assert.equal(retry.disabled,true);await new Promise(setImmediate);
 assert.equal(calls.length,1);assert.equal(calls[0].url,'/api/research/company-report');assert.equal(calls[0].body.pack_id,'pack-tencent');assert.equal(calls[0].body.use_ai,true);assert.equal(calls[0].body.assumptions.growth,.08);assert.equal(received[0].version,'new');assert.equal(retry.disabled,false);
});
