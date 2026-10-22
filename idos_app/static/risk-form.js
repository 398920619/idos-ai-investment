/* Human-readable portfolio editor; percentages are converted only at the API boundary. */
(()=>{
const host=document.getElementById('riskForm'),raw=document.getElementById('riskInput');
const fields={},holdings=[],scenarios=[];
const el=(t,text)=>{const n=document.createElement(t);if(text!==undefined)n.textContent=text;return n;};
function field(parent,label,key,value='',type='text'){
  const l=el('label',label),i=el('input');i.type=type;i.value=value;i.dataset.field=key;
  if(type==='number')i.step='any';l.append(i);parent.append(l);return i;
}
const grid=el('div');grid.className='grid';host.append(grid);
for(const [key,label,type] of [['capital','资金基数','number'],['currency','统一计价币种','text'],['horizon','持有期','text'],['funding_code','换出股票代码（留空为现金加仓）','text'],['basis','压力假设依据','text'],['cash_weight','现有现金（%）','number'],['cash_reserve','需要保留现金（%）','number'],['loss_budget','组合压力损失预算（%）','number'],['company_cap','单公司上限（%）','number'],['sector_cap','行业上限（%）','number'],['country_cap','国家上限（%）','number'],['liquidity_cap','按流动性允许新增（%）','number'],['code','目标股票代码','text'],['sector','目标行业','text'],['country','目标国家','text']])fields[key]=field(grid,label,key,'',type);
const holdingsBox=el('div'),scenarioBox=el('div');host.append(el('h3','现有持仓'),holdingsBox);
function holder(r={}){const card=el('div');card.className='item grid';const row={card};
  for(const [k,label] of [['code','代码'],['sector','行业'],['country','国家'],['weight','现有权重（%）']])row[k]=field(card,label,k,k==='weight'&&r[k]!=null?r[k]*100:r[k]??'',k==='weight'?'number':'text');
  const remove=el('button','移除持仓输入');remove.onclick=()=>{holdings.splice(holdings.indexOf(row),1);card.remove();updateLossFields();changed();};card.append(remove);holdings.push(row);holdingsBox.append(card);
  row.code.onchange=()=>{updateLossFields();changed();};return row;
}
function updateLossFields(){for(const s of scenarios){const old=new Map(s.lossInputs.map(x=>[x.code,x.input.value]));s.lossBox.replaceChildren();s.lossInputs=[];for(const h of holdings){const code=h.code.value;if(!code)continue;const input=field(s.lossBox,code+' 压力损失（%）','loss',old.get(code)??'','number');s.lossInputs.push({code,input});}}}
function scenario(r={}){const card=el('div');card.className='item';const grid=el('div');grid.className='grid';card.append(grid);const row={card,name:field(grid,'共同情景名称','name',r.name||''),source:field(grid,'情景来源 / 依据','source',r.source||''),target_loss:field(grid,'目标股票压力损失（%）','target_loss',r.target_loss!=null?r.target_loss*100:'','number'),lossBox:el('div'),lossInputs:[]};
 row.lossBox.className='grid';card.append(row.lossBox);const remove=el('button','移除情景输入');remove.onclick=()=>{scenarios.splice(scenarios.indexOf(row),1);card.remove();changed();};card.append(remove);scenarios.push(row);scenarioBox.append(card);updateLossFields();for(const x of row.lossInputs)x.input.value=r.losses?.[x.code]!=null?r.losses[x.code]*100:'';
}
const addHolding=el('button','＋ 添加持仓');addHolding.onclick=()=>{holder();changed();};host.append(addHolding,el('h3','共同压力情景'),el('p','每个情景必须覆盖所有持仓。损失为正，盈利为负；汇率、费用与跳空影响应包含在损失假设内。'),scenarioBox);
const addScenario=el('button','＋ 添加情景');addScenario.onclick=()=>{scenario();changed();};host.append(addScenario);
const percent=['cash_weight','cash_reserve','loss_budget','company_cap','sector_cap','country_cap','liquidity_cap'];
function number(i){if(!i.value.trim())throw Error('请填完整资金、权重与压力损失；未知值不要当作零');const n=Number(i.value);if(!Number.isFinite(n))throw Error('数值必须有限');return n;}
function read(){const p={capital:number(fields.capital),funding_code:fields.funding_code.value.trim()||null,currency:fields.currency.value,horizon:fields.horizon.value,basis:fields.basis.value,target:{}};for(const k of percent)p[k]=number(fields[k])/100;for(const k of ['code','sector','country'])p.target[k]=fields[k].value;
  p.holdings=holdings.map(r=>({code:r.code.value,sector:r.sector.value,country:r.country.value,weight:number(r.weight)/100}));
  p.scenarios=scenarios.map(r=>({name:r.name.value,source:r.source.value,target_loss:number(r.target_loss)/100,losses:Object.fromEntries(r.lossInputs.map(x=>[x.code,number(x.input)/100]))}));return p;
}
function changed(){document.getElementById('riskOutput').replaceChildren(el('p','输入已改变，请重新计算。'));try{raw.value=JSON.stringify(read(),null,2);}catch(_){raw.value='';}}
host.addEventListener('input',changed);
window.riskEditor={read,load(p){for(const k of Object.keys(fields))fields[k].value=percent.includes(k)&&p[k]!=null?p[k]*100:p[k]??p.target?.[k]??'';holdings.length=0;scenarios.length=0;holdingsBox.replaceChildren();scenarioBox.replaceChildren();for(const r of p.holdings||[])holder(r);for(const r of p.scenarios||[])scenario(r);raw.value=JSON.stringify(p,null,2);}};
})();
