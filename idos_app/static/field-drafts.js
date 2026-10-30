(function(global){
 'use strict';
 const prefix='idos-field-drafts/v1/';
 function scope(data){
  const code=String(data?.code||'').trim().toUpperCase(),period=String(data?.report_date||'');
  if(!/^[A-Z0-9.\-]{1,16}$/.test(code)||!/^\d{4}-\d{2}-\d{2}$/.test(period)||Number.isNaN(Date.parse(period))||new Date(period).toISOString().slice(0,10)!==period)return null;
  return JSON.stringify([String(data.market||''),code,period,String(data.financial_currency||'UNKNOWN').toUpperCase(),String(data.currency||'UNKNOWN').toUpperCase(),data.data_source==='sample'?'sample':'source']);
 }
 function create(fields,providedStorage){
  const allowed=new Set(fields),pending=new Map(),invalid=new Set();let failed=false,readIssue=false;
  const storage=()=>providedStorage===undefined?global.localStorage:providedStorage;
  const key=(identity,field)=>prefix+encodeURIComponent(identity)+'/'+field;
  function valid(values){return values&&typeof values==='object'&&['value','source','period','currency'].every(k=>typeof values[k]==='string'&&values[k].length<=(k==='source'?12000:128))&&typeof values.user_supplied==='boolean';}
  function flush(){
   try{const local=storage();if(!local)throw Error();for(const [k,raw] of pending){if(raw===null)local.removeItem(k);else local.setItem(k,raw);pending.delete(k);}failed=invalid.size>0;return !failed;}
   catch(_){failed=true;return false;}
  }
  function write(identity,field,values){
   if(!identity||!allowed.has(field))return;
   if(!valid(values)){invalid.add(key(identity,field));failed=true;return;}invalid.delete(key(identity,field));
   pending.set(key(identity,field),JSON.stringify({schema:1,scope:identity,field,values}));flush();
  }
  function remove(identity,field){if(!identity||!allowed.has(field))return;invalid.delete(key(identity,field));pending.set(key(identity,field),null);flush();}
  function load(identity){
   const rows=new Map();readIssue=false;if(!identity)return rows;
   for(const field of allowed){const k=key(identity,field);let raw;
    try{if(pending.has(k))raw=pending.get(k);else {const local=storage();if(!local)throw Error();raw=local.getItem(k);}}
    catch(_){failed=true;continue;}
    if(raw===null||raw===undefined)continue;
    try{if(typeof raw!=='string'||raw.length>20000)throw Error();const r=JSON.parse(raw);if(r.schema!==1||r.scope!==identity||r.field!==field||!valid(r.values))throw Error();
     rows.set(field,{value:r.values.value,source:r.values.source,period:r.values.period,currency:r.values.currency,user_supplied:r.values.user_supplied});
    }catch(_){readIssue=true;}
   }
   return rows;
  }
  function state(identity){return {pending:pending.size,failed,readIssue,message:!identity?'缺少可核对的公司或财报期间，草稿暂仅在当前页面保留。':invalid.size?'草稿内容过长或格式异常，尚未保存到本机；当前页面输入仍保留，请缩短内容后再试。':failed?'草稿本地保存或读取未完成，当前页面输入仍保留；请重试本地保存，刷新前请先留存输入。':readIssue?'部分本地草稿格式异常，已跳过，未用于计算。':'草稿自动保存在本机浏览器，按公司、财报期间及币种隔离；未经核验，未提交不参与计算。'};}
  return {load,write,remove,retry:flush,state};
 }
 global.IDOSFieldDrafts={scope,create};
})(window);
