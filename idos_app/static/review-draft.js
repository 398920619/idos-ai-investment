/* Tab-local, unverified review input. Restoration never submits a forecast. */
(() => {
 'use strict';
 const form=document.getElementById('reviewForm'),status=document.getElementById('reviewDraftStatus');
 if(!form||!status)return;
 const ids=['fThesis','fMetric','fPeriod','fDue','fPrediction','fTolerance','fSource','fVersion','fEvaluation','fSnapshot'];
 const fields=ids.map(id=>document.getElementById(id));
 if(fields.some(field=>!field))return;
 const key='idos-research-review-draft-v1';
 const initial='未冻结的输入仅在本标签页暂存；草稿未核验，需手动点击“冻结研究判断”才会保存为记录。';
 let submittedSignature=null,unsavedInPage=false;
 form.autocomplete='off';
 const capture=()=>Object.fromEntries(fields.map((field,i)=>[ids[i],field.value]));
 const signature=values=>JSON.stringify(ids.map(id=>values[id]));
 const valid=values=>values&&typeof values==='object'&&!Array.isArray(values)&&ids.every(id=>typeof values[id]==='string');
 function save(){
  const values=capture();
  if(signature(values)===submittedSignature)return;
  submittedSignature=null;
  try{
   if(ids.every(id=>values[id]==='')){sessionStorage.removeItem(key);status.textContent=initial;}
   else{sessionStorage.setItem(key,JSON.stringify({version:1,state:'draft',fields:values}));status.textContent='未冻结草稿已在本标签页暂存；未核验，不会自动冻结。';}
   unsavedInPage=false;
  }catch(_){unsavedInPage=true;status.textContent='无法暂存复盘草稿；当前输入仍保留，请在离页或刷新前复制各项内容。草稿未冻结、未核验。';}
 }
 function restore(){
  if(unsavedInPage)return;
  try{
   const raw=sessionStorage.getItem(key);if(!raw)return;
   const saved=JSON.parse(raw);
   if(saved?.version!==1||!['draft','submitted'].includes(saved.state)||(saved.state==='draft'&&!valid(saved.fields)))throw Error('不兼容草稿');
   if(saved.state==='submitted'){
    // A submission marker contains no financial or review values. Do not resurrect
    // a successfully frozen form via browser history/autofill as an unfrozen draft.
    for(const field of fields)field.value='';
    submittedSignature=signature(capture());
    status.textContent='上次输入已手动冻结，请在下方已冻结记录中查看；未恢复为未冻结草稿。';
   }else{
    for(let i=0;i<ids.length;i++)fields[i].value=saved.fields[ids[i]];
    submittedSignature=null;
    status.textContent='已恢复未冻结草稿（含未填完的字段）；草稿未核验，不会自动冻结，请核对后手动提交。';
   }
  }catch(_){status.textContent='复盘草稿无法读取或格式不兼容；未替换当前输入，也未自动冻结。请检查浏览器存储权限。';}
 }
 function markSubmitted(sent){
  if(!valid(sent))return;
  if(signature(capture())!==signature(sent)){
   save();status.textContent+=' 上一次提交已冻结；提交期间修改的当前输入仍是未冻结草稿。';return;
  }
  submittedSignature=signature(sent);
  try{
   sessionStorage.setItem(key,JSON.stringify({version:1,state:'submitted'}));
   unsavedInPage=false;
   status.textContent='本次输入已手动冻结为独立记录，不代表数据已核验；修改后会另存为未冻结草稿。';
  }catch(_){
   unsavedInPage=true;
   try{sessionStorage.removeItem(key);}catch(_){}
   status.textContent='冻结记录已保存，但草稿状态无法暂存；刷新后请先核对下方已冻结记录，避免重复提交。';
  }
 }
 form.addEventListener('input',save);form.addEventListener('change',save);
 window.addEventListener('pagehide',save);window.addEventListener('pageshow',restore);
 window.IDOSReviewDraft={capture,markSubmitted};
 restore();
})();
