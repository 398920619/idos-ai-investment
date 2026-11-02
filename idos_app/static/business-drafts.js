/* Tab-local, unverified input only. Never restores calculations or saved status. */
(function(global){'use strict';
 const clone=value=>JSON.parse(JSON.stringify(value));
 const object=value=>Boolean(value&&typeof value==='object'&&!Array.isArray(value));
 const context=(input,report)=>({code:String(input.company.code).toUpperCase(),report:String(input.company.report_version),period:String(report?.financial_period??input.company.period??''),currency:String(report?.financial_currency??input.company.currency??'')});
 const key=scope=>'idos-business-draft-v1:'+JSON.stringify([scope.code,scope.report,scope.period,scope.currency]);
 function valid(input,scope){
  if(!object(input)||!object(input.company)||String(input.company.code).toUpperCase()!==scope.code||input.company.report_version!==scope.report)return false;
  if(!['sources','canvas','stages','market'].every(k=>object(input[k])))return false;
  const optionalObject=(v,k)=>v[k]==null||object(v[k]);
  const source=v=>optionalObject(v,'source');
  if(!Object.values(input.sources).every(object)||!Object.values(input.canvas).every(c=>object(c)&&(c.evidence==null||Array.isArray(c.evidence))))return false;
  if(!Object.values(input.stages).every(s=>object(s)&&(s.cohorts==null||Array.isArray(s.cohorts)&&s.cohorts.every(object))))return false;
  if(input.operating_detail!=null){
   const d=input.operating_detail;if(!object(d)||!optionalObject(d,'stages')||!optionalObject(d,'cash_path'))return false;
   if(!Object.values(d.stages||{}).every(s=>object(s)&&optionalObject(s,'scope')&&optionalObject(s,'complete')&&optionalObject(s,'driver')&&(s.costs==null||Array.isArray(s.costs)&&s.costs.every(c=>object(c)&&source(c)))&&(!s.driver||optionalObject(s.driver,'values')&&source(s.driver))))return false;
   if(d.cash_path&&(!optionalObject(d.cash_path,'initial_source')||d.cash_path.rows!=null&&(!Array.isArray(d.cash_path.rows)||!d.cash_path.rows.every(r=>object(r)&&source(r)))))return false;
  }
  const safe=v=>!v||typeof v!=='object'||Object.entries(v).every(([k,x])=>!['__proto__','prototype','constructor'].includes(k)&&safe(x));
  return safe(input);
 }
 function create(storage){
  const memory=new Map();
  function write(scope,value){
   const id=key(scope),copy=clone(value);memory.set(id,copy);
   try{const encoded=JSON.stringify(copy);if(encoded.length>4000000)throw Error('草稿过大');storage().setItem(id,encoded);return {persisted:true};}
   catch(_){try{storage().setItem(id,JSON.stringify({version:1,status:'unpersisted',scope}));}catch(_){}return {persisted:false};}
  }
  return {
   read(scope){
    const id=key(scope);
    try{
     const raw=memory.has(id)?memory.get(id):JSON.parse(storage().getItem(id)||'null');
     if(raw===null)return {status:'empty'};
     if(raw.version!==1||!object(raw.scope)||key(raw.scope)!==id||!['draft','committed','discarded'].includes(raw.status))throw Error('不兼容');
     if(raw.status!=='draft')return {status:'empty'};
     if(!valid(raw.input,scope))throw Error('公司或版本不一致');
     return {status:'draft',input:clone(raw.input),baseVersion:raw.baseVersion||null};
    }catch(_){return {status:'unavailable'};}
   },
   save(scope,input,baseVersion){if(!valid(input,scope))return {persisted:false};return write(scope,{version:1,status:'draft',scope,input,baseVersion:baseVersion||null});},
   finish(scope,status='committed'){return write(scope,{version:1,status,scope});}
  };
 }
 global.IDOSBusinessDraft={context,key,create};
 if(typeof module!=='undefined'&&module.exports)module.exports=global.IDOSBusinessDraft;
})(typeof window!=='undefined'?window:globalThis);
