/* Human-readable portfolio editor; percentages are converted only at the API boundary. */
(()=>{
const host=document.getElementById('riskForm'),raw=document.getElementById('riskInput');
const fields={},holdings=[],scenarios=[];
let fieldSequence=0,holdingSequence=0,revision=0,unsavedInPage=false;
const draftKey='idos-portfolio-risk-draft-v1',draftStatus=elStatus();
function elStatus(){const n=document.createElement('p');n.setAttribute('role','status');n.className='muted';host.append(n);return n;}
host.autocomplete='off';
host.addEventListener('submit',event=>event.preventDefault());
const el=(t,text)=>{const n=document.createElement(t);if(text!==undefined)n.textContent=text;return n;};
function field(parent,label,key,value='',type='text'){
  const l=el('label',label),i=el('input');i.type=type;i.value=value;i.dataset.field=key;
  i.name='idos-risk-'+key+'-'+(++fieldSequence);
  if(type==='number')i.step='any';l.append(i);parent.append(l);return i;
}
const grid=el('div');grid.className='grid';host.append(grid);
for(const [key,label,type] of [['capital','资金基数','number'],['currency','统一计价币种','text'],['horizon','持有期','text'],['funding_code','换出股票代码（留空为现金加仓）','text'],['basis','压力假设依据','text'],['cash_weight','现有现金（%）','number'],['cash_reserve','需要保留现金（%）','number'],['loss_budget','组合压力损失预算（%）','number'],['company_cap','单公司上限（%）','number'],['sector_cap','行业上限（%）','number'],['country_cap','国家上限（%）','number'],['liquidity_cap','按流动性允许新增（%）','number'],['code','目标股票代码','text'],['sector','目标行业','text'],['country','目标国家','text']])fields[key]=field(grid,label,key,'',type);
const holdingsBox=el('div'),scenarioBox=el('div');host.append(el('h3','现有持仓'),holdingsBox);
function holder(r={},id){const card=el('div');card.className='item grid';if(!id){do{id='holding-'+(++holdingSequence);}while(holdings.some(h=>h.id===id));}const row={card,id};
  for(const [k,label] of [['code','代码'],['sector','行业'],['country','国家'],['weight','现有权重（%）']])row[k]=field(card,label,k,k==='weight'&&r[k]!=null?r[k]*100:r[k]??'',k==='weight'?'number':'text');
  const remove=el('button','移除持仓输入');remove.type='button';remove.onclick=()=>{holdings.splice(holdings.indexOf(row),1);card.remove();updateLossFields();changed();};card.append(remove);holdings.push(row);holdingsBox.append(card);
  row.code.onchange=()=>{updateLossFields();changed();};updateLossFields();return row;
}
function updateLossFields(){for(const s of scenarios){const old=new Map(s.lossInputs.map(x=>[x.holdingId,x.input.value]));s.lossBox.replaceChildren();s.lossInputs=[];for(const h of holdings){const code=h.code.value;const input=field(s.lossBox,(code||'未填代码持仓')+' 压力损失（%）','loss',old.get(h.id)??'','number');s.lossInputs.push({holdingId:h.id,code,input});}}}
function scenario(r={}){const card=el('div');card.className='item';const grid=el('div');grid.className='grid';card.append(grid);const row={card,name:field(grid,'共同情景名称','name',r.name||''),source:field(grid,'情景来源 / 依据','source',r.source||''),target_loss:field(grid,'目标股票压力损失（%）','target_loss',r.target_loss!=null?r.target_loss*100:'','number'),lossBox:el('div'),lossInputs:[]};
 row.lossBox.className='grid';card.append(row.lossBox);const remove=el('button','移除情景输入');remove.type='button';remove.onclick=()=>{scenarios.splice(scenarios.indexOf(row),1);card.remove();changed();};card.append(remove);scenarios.push(row);scenarioBox.append(card);updateLossFields();for(const x of row.lossInputs)x.input.value=r.losses?.[x.code]!=null?r.losses[x.code]*100:'';
}
const addHolding=el('button','＋ 添加持仓');addHolding.type='button';addHolding.onclick=()=>{holder();changed();};host.append(addHolding,el('h3','共同压力情景'),el('p','每个情景必须覆盖所有持仓。损失为正，盈利为负；汇率、费用与跳空影响应包含在损失假设内。'),scenarioBox);
const addScenario=el('button','＋ 添加情景');addScenario.type='button';addScenario.onclick=()=>{scenario();changed();};host.append(addScenario);
const percent=['cash_weight','cash_reserve','loss_budget','company_cap','sector_cap','country_cap','liquidity_cap'];
function number(i){if(!i.value.trim())throw Error('请填完整资金、权重与压力损失；未知值不要当作零');const n=Number(i.value);if(!Number.isFinite(n))throw Error('数值必须有限');return n;}
function read(){const p={capital:number(fields.capital),funding_code:fields.funding_code.value.trim()||null,currency:fields.currency.value,horizon:fields.horizon.value,basis:fields.basis.value,target:{}};for(const k of percent)p[k]=number(fields[k])/100;for(const k of ['code','sector','country'])p.target[k]=fields[k].value;
  p.holdings=holdings.map(r=>({code:r.code.value,sector:r.sector.value,country:r.country.value,weight:number(r.weight)/100}));
  p.scenarios=scenarios.map(r=>({name:r.name.value,source:r.source.value,target_loss:number(r.target_loss)/100,losses:Object.fromEntries(r.lossInputs.filter(x=>x.code).map(x=>[x.code,number(x.input)/100]))}));return p;
}
function changed(){revision++;document.getElementById('riskOutput').replaceChildren(el('p','输入已改变，请重新计算。'));try{raw.value=JSON.stringify(read(),null,2);}catch(_){raw.value='';}saveDraft();}
host.addEventListener('input',event=>{if(holdings.some(h=>h.code===event.target))updateLossFields();changed();});
function snapshot(){return {version:1,fields:Object.fromEntries(Object.entries(fields).map(([k,i])=>[k,i.value])),holdings:holdings.map(h=>({id:h.id,values:Object.fromEntries(['code','sector','country','weight'].map(k=>[k,h[k].value]))})),scenarios:scenarios.map(s=>({values:Object.fromEntries(['name','source','target_loss'].map(k=>[k,s[k].value])),losses:Object.fromEntries(s.lossInputs.map(x=>[x.holdingId,x.input.value]))})),raw:raw.value};}
function saveDraft(){try{sessionStorage.setItem(draftKey,JSON.stringify(snapshot()));unsavedInPage=false;draftStatus.textContent='输入草稿已在本标签页暂存；未核验，不会自动计算。';}catch(_){unsavedInPage=true;draftStatus.textContent='无法暂存草稿；当前输入仍保留，离页或刷新前请复制组合 JSON 或记录未填完的字段。';}}
function restoreDraft(){
 if(unsavedInPage)return;
 try{
  const saved=sessionStorage.getItem(draftKey);if(!saved)return;const p=JSON.parse(saved);
  const strings=(o,keys)=>o&&keys.every(k=>typeof o[k]==='string');
  if(p?.version!==1||!strings(p.fields,Object.keys(fields))||!Array.isArray(p.holdings)||!Array.isArray(p.scenarios)||typeof p.raw!=='string'||
   !p.holdings.every(h=>typeof h.id==='string'&&strings(h.values,['code','sector','country','weight']))||new Set(p.holdings.map(h=>h.id)).size!==p.holdings.length||
   !p.scenarios.every(s=>strings(s.values,['name','source','target_loss'])&&s.losses&&typeof s.losses==='object'&&!Array.isArray(s.losses)&&Object.values(s.losses).every(v=>typeof v==='string')))throw Error('草稿格式不兼容');
  for(const [k,i]of Object.entries(fields))i.value=p.fields[k];
  holdings.length=0;scenarios.length=0;holdingsBox.replaceChildren();scenarioBox.replaceChildren();
  for(const h of p.holdings){const row=holder({},h.id);for(const k of ['code','sector','country','weight'])row[k].value=h.values[k];}
  for(const s of p.scenarios){scenario();const row=scenarios[scenarios.length-1];for(const k of ['name','source','target_loss'])row[k].value=s.values[k];for(const x of row.lossInputs)x.input.value=s.losses[x.holdingId]??'';}
  raw.value=p.raw;revision++;document.getElementById('riskOutput').replaceChildren(el('p','草稿已恢复，请核对输入后重新计算。'));
  draftStatus.textContent='已恢复本标签页的输入草稿（含未填完的行）；未核验，不会自动计算。';
 }catch(_){draftStatus.textContent='草稿不可读取或格式不兼容；未替换当前输入。请检查浏览器存储权限或重新录入。';}
}
raw.addEventListener('input',()=>{revision++;saveDraft();});
window.addEventListener('pagehide',saveDraft);
window.addEventListener('pageshow',restoreDraft);
function validateImport(p){
 const object=v=>v&&typeof v==='object'&&!Array.isArray(v);
 if(!object(p)||(p.target!=null&&!object(p.target))||(p.holdings!=null&&(!Array.isArray(p.holdings)||!p.holdings.every(object)))||
  (p.scenarios!=null&&(!Array.isArray(p.scenarios)||!p.scenarios.every(s=>object(s)&&(s.losses==null||object(s.losses))))))throw Error('组合 JSON 结构无效：目标需为对象，持仓和情景需为对象数组；原表单已保留。');
}
window.riskEditor={read,revision:()=>revision,load(p){validateImport(p);for(const k of Object.keys(fields))fields[k].value=percent.includes(k)&&p[k]!=null?p[k]*100:p[k]??p.target?.[k]??'';holdings.length=0;scenarios.length=0;holdingsBox.replaceChildren();scenarioBox.replaceChildren();for(const r of p.holdings||[])holder(r);for(const r of p.scenarios||[])scenario(r);raw.value=JSON.stringify(p,null,2);revision++;saveDraft();}};
restoreDraft();
})();
