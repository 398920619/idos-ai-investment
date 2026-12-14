const {test}=require('node:test');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../chat.js'),'utf8');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
class Node {
 constructor(tag){this.tag=tag;this.children=[];this.dataset={};this.events={};this.attrs={};this.value='';this.content='';this.style={};}
 set textContent(value){this.content=String(value);this.children=[];}
 get textContent(){return this.content+this.children.map(n=>n.textContent).join('');}
 append(...nodes){this.children.push(...nodes);}
 insertBefore(node,ref){assert.ok(this.children.includes(ref));this.children.splice(this.children.indexOf(ref),0,node);}
 replaceChildren(...nodes){this.children=nodes;this.content='';}
 addEventListener(key,fn){this.events[key]=fn;}
 setAttribute(k,v){this.attrs[k]=v;}
 getAttribute(k){return this.attrs[k];}
 focus(){this.onfocus?.();}
}
const walk=n=>[n,...n.children.flatMap(walk)];
const reply=value=>({ok:true,json:async()=>value});
const report=revision=>({surface:'saved_report',stock:{code:'09992',name:'泡泡玛特',price:99},dirty:true,revision});
const frame=payload=>new TextEncoder().encode('data: '+JSON.stringify(payload)+'\n\n');
async function open(turns=[]){
 const dom=new Node('document');dom.body=new Node('body');dom.createElement=tag=>new Node(tag);
 dom.createTextNode=text=>Object.assign(new Node('text'),{textContent:text});dom.getElementById=()=>null;
 const calls=[],saved=[],w=new Node('window');w.page=report('old');w.getChatPageContext=()=>w.page;
 const fetch=async (url,options)=>{
  if(url==='/api/research/chat/info')return reply({ready:true});
  if(url==='/api/studio/sessions')return reply([{id:'s',title:'历史对话'}]);
  if(url==='/api/studio/sessions/s')return reply({turns});
  if(url==='/api/studio/sessions/s/turns'){saved.push(JSON.parse(options.body));return reply({ok:true});}
  assert.equal(url,'/api/research/chat');calls.push(JSON.parse(options.body));
  const body=new ReadableStream({start(controller){
   w.stream=controller;
   options.signal.addEventListener('abort',()=>controller.error(Error('aborted')));
  }});
  return {ok:true,body};
 };
 vm.runInNewContext(source,{window:w,document:dom,fetch,AbortController,TextDecoder,TextEncoder,crypto:require('node:crypto'),
  setTimeout,clearTimeout,requestAnimationFrame:setImmediate,cancelAnimationFrame:clearImmediate,
  localStorage:{getItem:()=>null,setItem(){}},innerWidth:1000,innerHeight:650});
 w.events.DOMContentLoaded();await tick();
 const byClass=cls=>walk(dom.body).find(n=>n.className===cls);
 const byTag=tag=>walk(dom.body).find(n=>n.tag===tag);
 const button=text=>walk(dom.body).find(n=>n.tag==='button'&&n.textContent===text);
 byClass('research-chat-toggle').onclick();
 const input=byTag('textarea'),form=byTag('form');
 const submit=async text=>{input.value=text;input.oninput();form.onsubmit({preventDefault(){}});await tick();};
 const finish=async text=>{
  w.stream.enqueue(frame({type:'delta',text}));w.stream.enqueue(frame({type:'done'}));w.stream.close();await tick();
 };
 return {w,calls,saved,byClass,button,submit,finish,dom,input,form};
}

test('frozen report defaults to local grounding, isolates histories by version and mode, and stores only identity',async()=>{
 const turns=[['old','report_question','complete'],['old','ask','complete'],['old','report_question','stopped'],['new','report_question','complete']]
  .map(([version,context_mode,status],i)=>({message:'Q'+i,answer:'A'+i,status,page:{...report(version),context_mode}}));
 const e=await open(turns);
 await e.submit('销售如何');
 assert.equal(e.calls[0].action,'report_question');
 assert.deepEqual(e.calls[0].page,{surface:'saved_report',stock:{code:'09992'},revision:'old'});
 assert.deepEqual(e.calls[0].history.map(m=>m.content),['Q0','A0']);
 await e.finish('第一版');
 assert.equal(e.saved[0].page.context_mode,'report_question');
 assert.deepEqual(e.saved[0].page.stock,{code:'09992'});
 await e.submit('继续');
 assert.deepEqual(e.calls[1].history.map(m=>m.content),['Q0','A0','销售如何','第一版']);
 await e.finish('答复');
 e.button('仅问本报告').onclick();await e.submit('普通提问');
 assert.deepEqual(e.calls[2].history.map(m=>m.content),['Q1','A1']);
 await e.finish('普通回答');
 e.w.page=report('new');await e.submit('另一版');
 assert.equal(e.calls[3].page.revision,'new');
 assert.equal(e.calls[3].action,'report_question');
 assert.deepEqual(e.calls[3].history.map(m=>m.content),['Q3','A3']);
 await e.finish('新版回答');
});

test('a stream preserves scroll position and a stopped reply is excluded from subsequent questions',async()=>{
 const e=await open();
 await e.submit('第一问');
 const logs=e.byClass('research-chat-log');
 Object.assign(logs,{scrollTop:43,clientHeight:100,scrollHeight:900});logs.events.scroll();
 const delta=frame({type:'delta',text:'一段文字\n\n继续'});
 for(let i=0;i<delta.length;i+=3)e.w.stream.enqueue(delta.slice(i,i+3));
 await tick();await tick();
 assert.equal(logs.scrollTop,43);assert.match(logs.textContent,/一段文字/);
 e.byClass('chat-latest').onclick();assert.equal(logs.scrollTop,900);
 e.button('停止生成').onclick();await tick();
 assert.equal(e.saved[0].status,'stopped');assert.equal(e.saved[0].answer,'一段文字\n\n继续');
 await e.submit('第二问');assert.deepEqual(e.calls[1].history,[]);
 await e.finish('完整回答');assert.equal(e.saved[1].status,'complete');
});

test('selection rewrite is isolated before and after sending',async()=>{
 const e=await open([{message:'旧问题',answer:'旧回答',status:'complete',page:{surface:'rewrite'}}]);
 const ancestor={nodeType:1,closest:selector=>selector.startsWith('#pageReport')?ancestor:null,classList:{contains:()=>false}};
 e.w.getSelection=()=>({isCollapsed:false,rangeCount:1,getRangeAt:()=>({commonAncestorContainer:ancestor,getBoundingClientRect:()=>({top:90,left:50})}),toString:()=>'只改这一句话',removeAllRanges(){}});
 e.dom.events.selectionchange();e.button('改写选段').onclick();await e.submit('写成短文');
 assert.equal(e.calls[0].selection,'只改这一句话');assert.equal(e.calls[0].action,'rewrite');
 assert.equal(e.calls[0].page,null);assert.deepEqual(e.calls[0].history,[]);
 await e.finish('新文');assert.equal(e.saved[0].page.surface,'rewrite');
 assert.ok(e.button('复制正文'));assert.ok(e.button('复制 Markdown'));
 e.w.page=null;await e.submit('聊天');assert.deepEqual(e.calls[1].history,[]);
 await e.finish('通用回复');
});

test('a changed report blocks the draft until its scope is reviewed',async()=>{
 const e=await open();e.input.value='这份报告';e.input.oninput();
 e.w.page=report('new');e.form.onsubmit({preventDefault(){}});await tick();
 assert.equal(e.calls.length,0);assert.match(e.byClass('chat-save-state').textContent,/已更换公司或报告/);
 await e.submit('这份报告');assert.equal(e.calls[0].page.revision,'new');await e.finish('答复');
});
