/* General, streaming chat. A stopped/failed answer never enters completed history. */
(() => {
 const make=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
 const titles={current_page:'读取当前页面',query_stock:'查询股票数据',screen_stocks:'筛选指定候选',value_stock:'运行估值模型',web_search:'搜索公开网页',read_web:'读取网页正文',peer_reference:'核验可比样本',unsupported:'拒绝未知工具'};
 window.addEventListener('DOMContentLoaded',()=>{
  const trigger=make('button','AI 对话','research-chat-toggle');trigger.type='button';trigger.setAttribute('aria-expanded','false');
  const panel=make('aside',undefined,'research-chat general-chat');panel.hidden=true;panel.setAttribute('aria-label','IDOS AI 对话');
  const head=make('div',undefined,'research-chat-head'),close=make('button','收起');close.type='button';head.append(make('h2','聊问题，也聊你的判断'),close);
  const service=make('p','正在检查 AI 服务…','research-note'),intro=make('p','直接提问即可。需要研究数据时，AI 会调用工具。对话保存在本机数据库；回答所需内容仍会发送给配置的AI服务。相关问题可按需读取页面输入。','research-note');
  const opts=make('details'),summary=make('summary','研究设置（可选）'),mode=make('select');mode.setAttribute('aria-label','工具数据模式');
  for(const [v,t] of [['live','实时查询，失败不回退样例'],['sample','演示样例，仅用于体验']]){const o=make('option',t);o.value=v;mode.append(o);}
  const label=make('label'),share=make('input');share.type='checkbox';share.checked=true;label.append(share,document.createTextNode('允许AI按需读取当前页面研究输入'));
  const context=make('p','当前没有研究公司','research-note');opts.append(summary,mode,label,context,make('p','一般聊天不会自动获取股票。网页搜索需要配置后端搜索服务；可按需读取公开HTTPS正文。实时股票工具范围以实际返回为准。','research-note'));
  const logs=make('div',undefined,'research-chat-log');logs.setAttribute('role','log');logs.setAttribute('aria-live','polite');
  const form=make('form'),input=make('textarea');input.rows=3;input.maxLength=8000;input.placeholder='任何想讨论的问题，直接问我…';input.setAttribute('aria-label','聊天问题');input.required=true;
  const actions=make('div',undefined,'chat-actions'),send=make('button','发送'),stop=make('button','停止生成'),retry=make('button','重试上一条'),reset=make('button','清空对话');send.type='submit';for(const b of[stop,retry,reset])b.type='button';stop.hidden=true;retry.hidden=true;actions.append(send,stop,retry,reset);form.append(input,actions);panel.append(head,service,intro,opts,logs,form);document.body.append(trigger,panel);
  let history=[],active=null,lastAttempt=null,requestNumber=0,sessionId=null,persisting=false;
  const sessionBar=make('div',undefined,'chat-sessions'),sessionSelect=make('select');sessionSelect.setAttribute('aria-label','历史对话');
  const newChat=make('button','新对话'),renameChat=make('button','重命名'),deleteChat=make('button','删除会话'),exportChat=make('button','导出'),saveState=make('span','正在恢复本地记录…','chat-save-state');
  for(const b of [newChat,renameChat,deleteChat,exportChat])b.type='button';
  sessionBar.append(sessionSelect,newChat,renameChat,deleteChat,exportChat,saveState);panel.insertBefore(sessionBar,logs);
  const memoryLabel=make('label'),memory=make('input');memory.type='checkbox';memoryLabel.append(memory,document.createTextNode('本次回答使用我确认保存的长期记忆'));opts.append(memoryLabel);
  async function api(path,p){const r=await fetch('/api/studio'+path,p===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});const j=await r.json();if(!r.ok)throw Error(j.detail||'本地保存失败');return j;}
  async function refreshSessions(){const rows=await api('/sessions');sessionSelect.replaceChildren();for(const r of rows){const o=make('option',r.title);o.value=r.id;sessionSelect.append(o);}if(sessionId)sessionSelect.value=sessionId;return rows;}
  async function restore(id){const data=await api('/sessions/'+id);sessionId=id;localStorage.setItem('idos-chat-session',id);logs.replaceChildren();history=[];lastAttempt=null;for(const t of data.turns){logs.append(make('div',t.message,'research-user'));const wrap=make('article',undefined,'chat-turn'),answer=make('div',undefined,'chat-markdown');draw(answer,t.answer);wrap.append(make('p',t.status==='complete'?'历史回答 · '+t.saved_at:'历史未完成回答，不加入上下文','research-note'),answer);for(const tool of t.tools||[])toolResult(tool,wrap);logs.append(wrap);if(t.status==='complete')history.push({role:'user',content:t.message},{role:'assistant',content:t.answer.slice(0,16000)});}history=history.slice(-16);saveState.textContent='本机已恢复';await refreshSessions();busy(false);}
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
  const ready=(async()=>{try{const rows=await refreshSessions(),saved=localStorage.getItem('idos-chat-session');if(rows.length)await restore(rows.some(r=>r.id===saved)?saved:rows[0].id);else await fresh();}catch(e){saveState.textContent='恢复失败：'+e.message;}})();
  const page=()=>share.checked?window.getChatPageContext?.()||null:null;
  const stamp=p=>JSON.stringify([p?.stock?.code,p?.revision,p?.dirty,p?.assumptions,p?.stock,p?.legacy,p?.legacy_pending]);
  const updateContext=()=>{const p=page();context.textContent=p?`${p.stock.name||p.stock.code} · ${p.surface==='saved_report'?'冻结历史报告 '+p.revision.slice(0,10)+'，非实时行情':p.dirty?'输入已修改，旧估值不可引用':'当前计算输入可供核验'}`:'当前不附带公司上下文';return p;};
  trigger.onclick=()=>{panel.hidden=!panel.hidden;trigger.setAttribute('aria-expanded',String(!panel.hidden));if(!panel.hidden){updateContext();input.focus();}};close.onclick=()=>{panel.hidden=true;trigger.setAttribute('aria-expanded','false');};share.onchange=updateContext;
  fetch('/api/research/chat/info').then(r=>r.json()).then(r=>{service.textContent=(r.ready?`AI 服务：${r.provider} · ${r.model}`:'AI 服务尚未配置')+' · '+(r.web_search?.configured?'网页搜索已配置':'网页搜索未配置');}).catch(()=>service.textContent='无法连接本地服务，请检查 IDOS 是否启动。');
  const draw=(root,text)=>{if(window.renderChatMarkdown)window.renderChatMarkdown(root,text);else root.textContent=text;};
  function busy(v){for(const b of [sessionSelect,newChat,renameChat,deleteChat,exportChat])b.disabled=v;send.disabled=v;stop.hidden=!v;reset.disabled=v;retry.hidden=v||!lastAttempt;input.disabled=v;}
  function toolResult(event,wrap){
   const d=make('details',undefined,'chat-tool-detail');d.append(make('summary',titles[event.name]||'工具结果'));
   const pre=make('pre',JSON.stringify(event.result,null,2));d.append(pre);
   const rows=event.name==='screen_stocks'?event.result.items:[];
   for(const row of rows||[]){const a=make('a',`${row.name||row.code} · 进入模型核验 →`);a.href='/?code='+encodeURIComponent(row.code)+'&mode='+mode.value+'#valuation';d.append(a);}
   wrap.append(d);
  }
  async function run(message,retrying=false){
   await ready;if(active||persisting)return;if(!sessionId){saveState.textContent='本地会话尚未建立，请刷新重试';return;}const snapshot=updateContext(),before=stamp(snapshot),id=++requestNumber;
   const controller=new AbortController();active={controller,id};lastAttempt=message;busy(true);
   if(!retrying)logs.append(make('div',message,'research-user'));
   const wrap=make('article',undefined,'chat-turn'),status=make('p',retrying?'正在重新回答…':'正在连接 AI…','research-note'),answer=make('div',undefined,'chat-markdown'),tools=make('div');wrap.append(status,answer,tools);logs.append(wrap);
   let text='',done=false,failed=false,lastPaint=0;const savedTools=[],turnId=crypto.randomUUID(),sentSession=sessionId;
   const paint=force=>{if(force||performance.now()-lastPaint>80){draw(answer,text);lastPaint=performance.now();logs.scrollTop=logs.scrollHeight;}};
   const timeout=setTimeout(()=>controller.abort('timeout'),250000);
   try{
    const response=await fetch('/api/research/chat',{method:'POST',headers:{'Content-Type':'application/json'},signal:controller.signal,body:JSON.stringify({message,history:history.slice(-16),mode:mode.value,page:snapshot,use_memory:memory.checked,stream:true})});
    if(!response.ok){let error;try{error=await response.json();}catch(_){}throw Error(error?.detail||`请求失败（${response.status}）`);}
    if(!response.body)throw Error('浏览器未提供流式响应');
    const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='';
    try{
     while(true){const chunk=await reader.read();if(chunk.done)break;buffer+=decoder.decode(chunk.value,{stream:true});let end;
      while((end=buffer.indexOf('\n\n'))>=0){const packet=buffer.slice(0,end);buffer=buffer.slice(end+2);if(!packet.startsWith('data: '))continue;const event=JSON.parse(packet.slice(6));
       if(event.type==='meta'){service.textContent=`AI 服务：${event.provider} · ${event.model}`;status.textContent='AI 正在回答…';}
       if(event.type==='delta'){text+=event.text;paint(false);}
       if(event.type==='tool_start')status.textContent=(titles[event.name]||'调用研究工具')+'…';
       if(event.type==='tool_result'){savedTools.push(event);toolResult(event,tools);status.textContent='已取得工具结果，AI 正在分析…';}
       if(event.type==='error'){failed=true;status.textContent=event.message;}
       if(event.type==='done')done=true;
      }
     }
    }finally{reader.releaseLock();}
    paint(true);
    if(done&&!failed){status.textContent='回答完成';history.push({role:'user',content:message},{role:'assistant',content:text.slice(0,16000)});history=history.slice(-16);lastAttempt=null;}
    else if(!failed)throw Error('连接提前结束，回答可能不完整。');
   }catch(error){paint(true);status.textContent=controller.signal.aborted?(controller.signal.reason==='timeout'?'请求超时，已停止等待。':'已停止生成；本条未加入后续对话上下文。'):error.message;}
   finally{clearTimeout(timeout);saveState.textContent='正在保存本机…';try{await api('/sessions/'+sentSession+'/turns',{id:turnId,message,answer:text,status:done&&!failed&&!controller.signal.aborted?'complete':controller.signal.aborted?'stopped':'error',tools:savedTools,page:snapshot,provider:service.textContent});saveState.textContent='已保存到本机';}catch(e){saveState.textContent='保存失败：'+e.message+'；请复制回答后重试';}if(stamp(page())!==before)wrap.append(make('p','页面公司或输入已改变。本条回答基于发送时快照；下一条将读取最新输入。','chat-stale'));if(active?.id===id)active=null;busy(false);input.focus();logs.scrollTop=logs.scrollHeight;}
  }
  form.onsubmit=e=>{e.preventDefault();const text=input.value.trim();if(!text||active)return;input.value='';run(text);};
  stop.onclick=()=>active?.controller.abort('user');retry.onclick=()=>{if(lastAttempt)run(lastAttempt,true);};reset.textContent='新建空白对话';reset.onclick=()=>operate(fresh);
  input.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();form.requestSubmit();}};
  window.addEventListener('pagehide',()=>active?.controller.abort('pagehide'));
 });
})();
