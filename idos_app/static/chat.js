/* General, streaming chat. A stopped/failed answer never enters completed history. */
(() => {
 const make=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
 const titles={current_page:'读取当前页面',company_evidence:'检索已归档的公开披露',query_stock:'查询股票数据',screen_stocks:'筛选指定候选',value_stock:'运行估值模型',web_search:'搜索公开网页',read_web:'读取网页正文',peer_reference:'核验可比样本',unsupported:'拒绝未知工具'};
 const frozen=p=>p?.surface==='saved_report';
 const identity=p=>frozen(p)?{surface:p.surface,stock:{code:p.stock.code},revision:p.revision}:p;
 const storedPage=(p,action)=>action==='rewrite'?{surface:'rewrite'}:frozen(p)?{...identity(p),context_mode:action}:p;
 const scope=p=>frozen(p)?'report/'+p.stock.code+'/'+p.revision:p?.stock?.code?'stock/'+p.stock.code:'general';
 const historyKey=p=>scope(p)+(frozen(p)?'/'+(p.context_mode||'ask'):'');
 const archiveLabel=p=>frozen(p)?' · '+p.stock.code+' / '+String(p.revision).slice(0,10):'';
 const size=value=>new TextEncoder().encode(JSON.stringify(value)).length;
 function relevantHistory(history,p){
  const result=[];
  let bytes=0;
  for(const entry of history.slice().reverse()){
   if(entry.scope!==historyKey(p))continue;
   if(result.length>=16)break;
   bytes+=size(entry);
   if(bytes>125000)break;
   result.unshift({role:entry.role,content:entry.content});
  }
  if(result[0]?.role==='assistant')result.shift();
  return result;
 }
 function savedTurn(turn){
  if(size(turn)<195000)return turn;
  // Keep the complete dialogue even when multiple tool snapshots exceed the local limit.
  return {...turn,tools:turn.tools.map(t=>({name:t.name,result:{note:'本轮资料较长，仅保存工具名称及报告版本。',report_version:t.result?.report_version}})),
   page:frozen(turn.page)?turn.page:turn.page?{surface:turn.page.surface,stock:{code:turn.page.stock?.code},snapshot_omitted:true}:null};
 }
 window.addEventListener('DOMContentLoaded',()=>{
  const trigger=make('button','AI 对话','research-chat-toggle');trigger.type='button';trigger.setAttribute('aria-expanded','false');
  const panel=make('aside',undefined,'research-chat general-chat');panel.hidden=true;panel.setAttribute('aria-label','IDOS AI 对话');
  const head=make('div',undefined,'research-chat-head'),close=make('button','收起');close.type='button';head.append(make('h2','聊问题，也聊你的判断'),close);
  const service=make('p','正在检查 AI 服务…','research-note'),intro=make('p','对话保存在本机，提问和必要资料会发送给配置的 AI 服务。选中文字可追问或改写。','research-note');
  const opts=make('details'),summary=make('summary','会话与研究设置'),mode=make('select');mode.setAttribute('aria-label','工具数据模式');
  for(const [v,t] of [['live','实时查询，失败不回退样例'],['sample','演示样例，仅用于体验']]){const o=make('option',t);o.value=v;mode.append(o);}
  const label=make('label'),share=make('input');share.type='checkbox';share.checked=true;label.append(share,document.createTextNode('允许AI按需读取当前页面研究输入'));
  const context=make('p','当前没有研究公司','research-note chat-context');opts.append(summary,service,mode,label,make('p','一般聊天不会自动获取股票。网页搜索需要配置后端搜索服务。不同公司和报告版本的对话历史分开使用。','research-note'));
  const logs=make('div',undefined,'research-chat-log');logs.setAttribute('role','log');logs.setAttribute('aria-live','polite');
  const form=make('form'),input=make('textarea');input.rows=3;input.maxLength=8000;input.placeholder='任何想讨论的问题，直接问我…';input.setAttribute('aria-label','聊天问题');input.required=true;
  const actions=make('div',undefined,'chat-actions'),send=make('button','发送'),stop=make('button','停止生成'),retry=make('button','重试上一条'),reset=make('button','新对话');send.type='submit';for(const b of[stop,retry,reset])b.type='button';stop.hidden=true;retry.hidden=true;actions.append(send,stop,retry,reset);form.append(input,actions);panel.append(head,intro,opts,logs,form);document.body.append(trigger,panel);
  let history=[],active=null,lastAttempt=null,requestNumber=0,sessionId=null,persisting=false,following=true,quote=null;
  const sessionBar=make('div',undefined,'chat-sessions'),sessionSelect=make('select');sessionSelect.setAttribute('aria-label','历史对话');
  const newChat=make('button','新对话'),renameChat=make('button','重命名'),deleteChat=make('button','删除会话'),exportChat=make('button','导出'),saveState=make('span','正在恢复本地记录…','chat-save-state');
  for(const b of [newChat,renameChat,deleteChat,exportChat])b.type='button';
  sessionBar.append(sessionSelect,newChat,renameChat,deleteChat,exportChat);opts.insertBefore(sessionBar,service);panel.insertBefore(context,logs);
  const latest=make('button','↓ 回到最新回答','chat-latest');latest.type='button';latest.hidden=true;panel.insertBefore(latest,form);
  const reportOnly=make('button','仅问本报告','chat-report-only');reportOnly.type='button';reportOnly.hidden=true;reportOnly.setAttribute('aria-pressed','false');
  actions.insertBefore(reportOnly,reset);actions.append(saveState);saveState.setAttribute('role','status');
  const quoteRow=make('div',undefined,'chat-quote'),quoteText=make('span'),removeQuote=make('button','×');
  removeQuote.type='button';removeQuote.setAttribute('aria-label','移除选段');quoteRow.append(quoteText,removeQuote);quoteRow.hidden=true;form.insertBefore(quoteRow,input);
  function remember(message,answer,p){
   // Rewrites are visible locally but are never part of a later AI question.
   if(p?.surface==='rewrite')return;
   history.push({role:'user',content:message,scope:historyKey(p)},{role:'assistant',content:answer.slice(0,16000),scope:historyKey(p)});
   history=history.slice(-128);
  }
  function scrollLatest(){
   if(following&&!panel.hidden){logs.scrollTop=logs.scrollHeight;latest.hidden=true;}
  }
  logs.addEventListener('scroll',()=>{
   if(panel.hidden)return;
   following=logs.scrollHeight-logs.clientHeight-logs.scrollTop<=24;
   latest.hidden=following;
  },{passive:true});
  latest.onclick=()=>{following=true;scrollLatest();};
  const memoryLabel=make('label'),memory=make('input');memory.type='checkbox';memoryLabel.append(memory,document.createTextNode('本次回答使用我确认保存的长期记忆'));opts.append(memoryLabel);
  async function api(path,p){const r=await fetch('/api/studio'+path,p===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});const j=await r.json();if(!r.ok)throw Error(j.detail||'本地保存失败');return j;}
  async function refreshSessions(){const rows=await api('/sessions');sessionSelect.replaceChildren();for(const r of rows){const o=make('option',r.title);o.value=r.id;sessionSelect.append(o);}if(sessionId)sessionSelect.value=sessionId;return rows;}
  async function restore(id){
   const data=await api('/sessions/'+id);
   if(sessionId&&sessionId!==id){clearQuote();input.value='';draftScope=null;}
   sessionId=id;try{localStorage.setItem('idos-chat-session',id);}catch(_){}logs.replaceChildren();history=[];lastAttempt=null;
   for(const t of data.turns){
    logs.append(make('div',t.message,'research-user'));
    const wrap=make('article',undefined,'chat-turn'),answer=make('div',undefined,'chat-markdown');
    answer.dataset.scope=scope(t.page);draw(answer,t.answer);
    wrap.append(make('p',(t.status==='complete'?'历史回答 · '+t.saved_at:'历史未完成回答，不加入上下文')+archiveLabel(t.page),'research-note'),answer);
    if(t.status==='complete')copyActions(wrap,answer,t.answer);
    for(const tool of t.tools||[])toolResult(tool,wrap);
    logs.append(wrap);if(t.status==='complete')remember(t.message,t.answer,t.page);
   }
   following=true;scrollLatest();saveState.textContent='本机已恢复';await refreshSessions();busy(false);
  }
  async function fresh(){const row=await api('/sessions',{});await restore(row.id);}
  async function operate(fn){if(active||persisting)return;persisting=true;busy(true);try{await fn();}catch(e){saveState.textContent=e.message;}finally{persisting=false;busy(false);}}
  newChat.onclick=()=>operate(fresh);sessionSelect.onchange=()=>operate(()=>restore(sessionSelect.value));
  renameChat.onclick=async()=>{await operate(async()=>{
   const selectedSession=sessionId;
   if(!selectedSession)throw Error('请先选择本地会话');
   await window.IDOSInputDialog.open({title:'重命名会话',fields:[{key:'title',label:'新的会话名称',value:sessionSelect.selectedOptions[0]?.textContent||'',maxLength:120}],
    onSubmit:async values=>{await api('/sessions/'+selectedSession,{title:values.title});await refreshSessions();}});
  });if(renameChat.isConnected&&!renameChat.disabled)renameChat.focus();};
  deleteChat.onclick=async()=>{await operate(async()=>{
   const selectedSession=sessionId;if(!selectedSession)throw Error('请先选择本地会话');
   await window.IDOSInputDialog.open({title:'删除本地会话',description:'删除这段本地会话及消息？可先取消并导出备份。删除后无法恢复。',fields:[],submitText:'确认删除',
    onSubmit:async()=>{await api('/sessions/'+selectedSession,{delete:true});await fresh();}});
  });if(deleteChat.isConnected&&!deleteChat.disabled)deleteChat.focus();};
  exportChat.onclick=()=>operate(async()=>{const data=await api('/sessions/'+sessionId);const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=make('a','');a.href=url;a.download='IDOS-chat-'+sessionId+'.json';a.click();URL.revokeObjectURL(url);});
  const ready=(async()=>{try{const rows=await refreshSessions();let saved;try{saved=localStorage.getItem('idos-chat-session');}catch(_){}if(rows.length)await restore(rows.some(r=>r.id===saved)?saved:rows[0].id);else await fresh();}catch(e){saveState.textContent='恢复失败：'+e.message;}})();
  const page=()=>share.checked?window.getChatPageContext?.()||null:null;
  const stamp=p=>JSON.stringify([p?.stock?.code,p?.revision,p?.dirty,p?.assumptions,p?.stock,p?.legacy,p?.legacy_pending]);
  let reportScope=null,draftScope=null;
  function updateContext(){
   const p=page();
   reportOnly.hidden=!frozen(p)||quote?.action==='rewrite';
   const current=scope(p);
   // A selected report is grounded locally on the first round, unless the user
   // deliberately switches to general chat. Never turn that off after a send.
   if(reportScope!==current)reportOnly.setAttribute('aria-pressed',String(frozen(p)));
   reportScope=current;
   const strict=frozen(p)&&reportOnly.getAttribute('aria-pressed')==='true';
   memory.disabled=strict||quote?.action==='rewrite';
   context.textContent=quote?.action==='rewrite'?'仅发送选段和改写要求，不附带历史、页面或记忆。':
    p?(p.stock.name||p.stock.code)+' · '+(frozen(p)?'冻结报告 '+String(p.revision).slice(0,10)+(strict?' · 仅引用本版归档':' · 普通对话，可按需使用外部工具'):p.dirty?'输入已修改，旧估值不可引用':'当前输入可核验'):'当前不附带公司页面';
   return p;
  }
  reportOnly.onclick=()=>{
   const p=updateContext();if(!frozen(p))return;
   const pressed=reportOnly.getAttribute('aria-pressed')!=='true';
   reportOnly.setAttribute('aria-pressed',String(pressed));
   updateContext();
   input.focus();
  };
  function openPanel(){
   panel.hidden=false;trigger.setAttribute('aria-expanded','true');updateContext();scrollLatest();input.focus({preventScroll:true});
  }
  close.onclick=()=>{panel.hidden=true;trigger.setAttribute('aria-expanded','false');};
  trigger.onclick=()=>panel.hidden?openPanel():close.onclick();
  share.onchange=()=>{draftScope=null;updateContext();};
  input.onfocus=updateContext;
  input.oninput=()=>{if(!input.value.trim())draftScope=null;else if(!draftScope)draftScope=scope(page());};
  const reportHost=document.getElementById('report');
  if(reportHost&&typeof MutationObserver!=='undefined'){
   const observer=new MutationObserver(()=>{if(!panel.hidden)updateContext();});
   observer.observe(reportHost,{childList:true,subtree:true});
   for(const node of [document.body,document.getElementById('pageReport')])if(node)observer.observe(node,{attributes:true,attributeFilter:['class']});
  }
  const selectionBar=make('div',undefined,'chat-selection');
  const ask=make('button','追问选段'),rewrite=make('button','改写选段');
  ask.type=rewrite.type='button';selectionBar.hidden=true;selectionBar.append(ask,rewrite);document.body.append(selectionBar);
  let picked=null;
  function clearQuote(){
   quote=null;quoteText.textContent='';quoteRow.hidden=true;input.placeholder='任何想讨论的问题，直接问我…';
   updateContext();
  }
  removeQuote.onclick=()=>{clearQuote();input.focus();};
  function showSelection(){
   const s=window.getSelection();
   selectionBar.hidden=true;
   if(!s||s.isCollapsed||s.rangeCount!==1)return;
   const range=s.getRangeAt(0),ancestor=range.commonAncestorContainer;
   const node=ancestor.nodeType===1?ancestor:ancestor.parentElement;
   const source=node?.closest('#pageReport #report,.general-chat .chat-markdown');
   if(!source||source.closest('textarea,input,button,[contenteditable="true"]'))return;
   const text=s.toString().trim();if(!text||text.length>4000)return;
   const p=page(),fromReport=!source.classList.contains('chat-markdown');
   if(fromReport&&share.checked&&!frozen(p))return;
   // An older answer stays selectable, but never silently attaches a different archive.
   const origin=fromReport?scope(p):source.dataset.scope;
   picked={text,origin,report:origin?.startsWith('report/')};
   const bounds=range.getBoundingClientRect();
   selectionBar.hidden=false;
   selectionBar.style.left=Math.max(8,Math.min(innerWidth-selectionBar.offsetWidth-8,bounds.left))+'px';
   selectionBar.style.top=Math.max(6,Math.min(innerHeight-selectionBar.offsetHeight-6,bounds.top>55?bounds.top-selectionBar.offsetHeight-5:bounds.bottom+5))+'px';
  }
  document.addEventListener('selectionchange',showSelection);
  window.addEventListener('scroll',()=>{selectionBar.hidden=true;},{capture:true,passive:true});
  document.addEventListener('keydown',e=>{if(e.key==='Escape')selectionBar.hidden=true;});
  selectionBar.onmousedown=e=>e.preventDefault();
  function attach(action){
   if(!picked)return;
   quote={...picked,action};selectionBar.hidden=true;window.getSelection()?.removeAllRanges();
   quoteText.textContent=(action==='rewrite'?'改写 · ':'追问 · ')+quote.text;quoteRow.hidden=false;
   input.placeholder=action==='rewrite'?'例如，改成适合公众号的短文，保留数字和出处':'想进一步了解这段话的哪一点？';
   openPanel();
   if(action==='ask'&&quote.report&&quote.origin===scope(page()))reportOnly.setAttribute('aria-pressed','true');
   updateContext();
  }
  ask.onclick=()=>attach('ask');rewrite.onclick=()=>attach('rewrite');
  fetch('/api/research/chat/info').then(r=>r.json()).then(r=>{service.textContent=(r.ready?`AI 服务：${r.provider} · ${r.model}`:'AI 服务尚未配置')+' · '+(r.web_search?.configured?'网页搜索已配置':'网页搜索未配置');}).catch(()=>service.textContent='无法连接本地服务，请检查 IDOS 是否启动。');
  const draw=(root,text)=>{try{if(window.renderChatMarkdown)window.renderChatMarkdown(root,text);else root.textContent=text;}catch(_){root.textContent=text;}};
  function copyActions(host,answer,markdown){
   const actions=make('div',undefined,'chat-copy-actions');
   for(const [title,read] of [['复制正文',()=>answer.innerText||answer.textContent],['复制 Markdown',()=>markdown]]){
    const b=make('button',title);b.type='button';
    b.onclick=async()=>{
     try{await navigator.clipboard.writeText(read());b.textContent='已复制';}
     catch(_){b.textContent='请手动选择复制';}
     setTimeout(()=>{b.textContent=title;},1800);
    };
    actions.append(b);
   }
   host.append(actions);
  }
  function busy(v){
   for(const b of [sessionSelect,newChat,renameChat,deleteChat,exportChat])b.disabled=v;
   send.disabled=v;stop.hidden=!active;reset.disabled=v;retry.hidden=v||!lastAttempt;
   if(!quote)input.placeholder=active?'可先写下一条，当前回答结束后发送…':'任何想讨论的问题，直接问我…';
  }
  function liveAnswer(answer){
   // Append text nodes between paragraph boundaries. Never reparse the whole
   // growing transcript on every token. Final rendering uses the safe parser.
   let tail=make('div',undefined,'chat-tail'),buffer='',frame=0;
   answer.append(tail);
   function paint(){
    frame=0;
    const boundary=buffer.lastIndexOf('\n\n');
    if(boundary>0){
     const block=buffer.slice(0,boundary);
     if((block.match(/^\s*(?:\x60{3}|~{3})/gm)||[]).length%2===0&&(block.match(/\$\$|\\\[|\\\]/g)||[]).length%2===0){
      const formatted=make('div');draw(formatted,block);answer.insertBefore(formatted,tail);
      buffer=buffer.slice(boundary+2);tail.textContent=buffer;
     }
    }
    scrollLatest();
   }
   return {
    add(chunk){buffer+=chunk;tail.append(document.createTextNode(chunk));if(!frame)frame=requestAnimationFrame(paint);},
    finish(text){if(frame)cancelAnimationFrame(frame);frame=0;draw(answer,text);scrollLatest();}
   };
  }
  function toolResult(event,wrap){
   const d=make('details',undefined,'chat-tool-detail');
   const saved=event.result?.saved_research;
   const kind=saved?.record_kind==='report_candidate'?'候选版本，待核对':'已保存报告';
   d.append(make('summary',saved?kind+' · '+String(event.result.report_version).slice(0,10)+' · 核对引用范围':titles[event.name]||'工具结果'));
   if(saved){
    const items=(saved.sections||[]).filter(section=>section.evidence?.length);
    d.append(make('p','存档时间 '+(saved.created_at||'待核对')+'。本轮摘选涉及 '+items.length+' 个章节，未刷新行情。'));
    if(items.length)d.append(make('p',items.map(s=>s.title+'（'+s.evidence.length+'）').join('、')));
    const missing=saved.quality?.strategy_missing;
    if(Array.isArray(missing)&&missing.length)d.append(make('p','待补策略依据 '+missing.join('、')));
   }
   const pre=make('pre',JSON.stringify(event.result,null,2));d.append(pre);
   const rows=event.name==='screen_stocks'?event.result.items:[];
   for(const row of rows||[]){const a=make('a',`${row.name||row.code} · 进入模型核验 →`);a.href='/?code='+encodeURIComponent(row.code)+'&mode='+mode.value+'#valuation';d.append(a);}
   wrap.append(d);
  }
  async function run(attempt,retrying=false){
   await ready;if(active||persisting)return;
   if(!sessionId){saveState.textContent='本地会话尚未建立，请刷新重试';return;}
   const {message,selection,action,snapshot,sentSession,useMemory,dataMode}=attempt;
   const before=stamp(snapshot);
   if(sentSession!==sessionId||(action!=='rewrite'&&before!==stamp(identity(page())))||(useMemory&&!memory.checked)){
    saveState.textContent='会话、页面或授权已变化，请确认后重新发送。';return;
   }
   if(!retrying&&(input.value.trim()!==message||selection!==(quote?.text||'')))return;
   const displayed=selection?message+'\n\n'+(action==='rewrite'?'改写选段':'追问选段')+' · '+selection:message;
   if(displayed.length>8000){saveState.textContent='选段和问题合计超出 8000 字，请缩短。';return;}
   const archivePage=storedPage(snapshot,action);
   const body={message,selection,action,history:action==='rewrite'?[]:relevantHistory(history,archivePage),
    mode:dataMode,page:snapshot,use_memory:useMemory,stream:true};
   if(size(body)>255000)body.history=[];
   if(size(body)>255000){saveState.textContent='页面资料过长，请缩短输入或关闭页面共享。';return;}
   const id=++requestNumber,controller=new AbortController();active={controller,id};lastAttempt=attempt;
   if(!retrying){input.value='';draftScope=null;clearQuote();logs.append(make('div',displayed,'research-user'));}
   busy(true);
   const wrap=make('article',undefined,'chat-turn'),status=make('p',retrying?'正在重新回答…':'正在连接 AI…','research-note'),answer=make('div',undefined,'chat-markdown'),tools=make('div');
   answer.dataset.scope=scope(snapshot);wrap.append(status,answer,tools);logs.append(wrap);
   following=true;scrollLatest();
   const stream=liveAnswer(answer);
   let text='',done=false,failed=false;const savedTools=[],turnId=crypto.randomUUID();
   const timeout=setTimeout(()=>controller.abort('timeout'),250000);
   try{
    const response=await fetch('/api/research/chat',{method:'POST',headers:{'Content-Type':'application/json'},signal:controller.signal,body:JSON.stringify(body)});
    if(!response.ok){let error;try{error=await response.json();}catch(_){}throw Error(error?.detail||`请求失败（${response.status}）`);}
    if(!response.body)throw Error('浏览器未提供流式响应');
    const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='';
    try{
     while(true){const chunk=await reader.read();if(chunk.done)break;buffer+=decoder.decode(chunk.value,{stream:true});let end;
      while((end=buffer.indexOf('\n\n'))>=0){const packet=buffer.slice(0,end);buffer=buffer.slice(end+2);if(!packet.startsWith('data: '))continue;const event=JSON.parse(packet.slice(6));
       if(event.type==='meta'){service.textContent=`AI 服务：${event.provider} · ${event.model}`;status.textContent='AI 正在回答…';}
       if(event.type==='delta'){text+=event.text;stream.add(event.text);}
       if(event.type==='tool_start')status.textContent=(titles[event.name]||'调用研究工具')+'…';
       if(event.type==='tool_result'){
        savedTools.push(event);toolResult(event,tools);
        status.textContent=event.result?.error?'资料读取未成功，正在核对可用信息…':'正在分析工具返回的资料…';scrollLatest();
       }
       if(event.type==='error'){failed=true;status.textContent=event.message;}
       if(event.type==='done')done=true;
      }
     }
    }finally{reader.releaseLock();}
    if(done&&!failed&&!controller.signal.aborted){
     status.textContent=(action==='rewrite'?'改写完成':'回答完成')+archiveLabel(snapshot);
     remember(displayed,text,archivePage);lastAttempt=null;
    }else if(!failed)throw Error('连接提前结束，回答可能不完整。');
   }catch(error){
    failed=true;
    status.textContent=controller.signal.aborted?(controller.signal.reason==='timeout'?'请求超时，已停止等待。':'已停止生成，本条不加入后续对话。'):error.message;
   }finally{
    clearTimeout(timeout);stop.hidden=true;stream.finish(text);saveState.textContent='正在保存本机…';
    if(done&&!failed&&!controller.signal.aborted)copyActions(wrap,answer,text);
    try{
     const turn=savedTurn({id:turnId,message:displayed,answer:text,status:controller.signal.aborted?'stopped':done&&!failed?'complete':'error',tools:savedTools,page:archivePage,provider:service.textContent});
     await api('/sessions/'+sentSession+'/turns',turn);
     saveState.textContent='已保存到本机';
    }catch(e){saveState.textContent='保存失败：'+e.message+'，请复制回答后重试';}
    if(action!=='rewrite'&&stamp(identity(page()))!==before)wrap.append(make('p','页面已变化，本回答基于发送时的版本。','chat-stale'));
    if(active?.id===id)active=null;busy(false);updateContext();scrollLatest();
   }
  }
  form.onsubmit=e=>{
   e.preventDefault();const message=input.value.trim();if(!message||active||persisting)return;
   const p=updateContext(),editing=quote?.action==='rewrite';
   if(!editing&&draftScope&&draftScope!==scope(p)){
    draftScope=scope(p);saveState.textContent='已更换公司或报告，请核对上方范围。再次发送将使用当前页面。';return;
   }
   const restricted=reportOnly.getAttribute('aria-pressed')==='true';
   if(!editing&&((restricted&&(!frozen(p)||reportScope!==scope(p)))||(quote&&quote.origin!==scope(p)&&share.checked))){
    saveState.textContent='选段与当前页面不一致，请切回原版本或移除选段。';return;
   }
   const action=editing?'rewrite':restricted?'report_question':'ask';
   run({message,selection:quote?.text||'',action,snapshot:editing?null:identity(p),
    useMemory:action==='ask'&&memory.checked,dataMode:mode.value,sentSession:sessionId});
  };
  stop.onclick=()=>active?.controller.abort('user');retry.onclick=()=>{if(lastAttempt)run(lastAttempt,true);};
  reset.onclick=()=>operate(fresh);
  input.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();form.requestSubmit();}};
  window.addEventListener('pagehide',()=>active?.controller.abort('pagehide'));
 });
})();
