/* Optional operating working papers; never auto-apply them to legacy UE inputs. */
(function(global){'use strict';
 const names={current:'当前',breakeven:'盈亏平衡',mature:'终局/成熟'};
 const driverFields={retail:['daily_visitors','conversion','operating_days'],restaurant:['tables','turns_per_day','guests_per_table','operating_days'],manufacturing:['daily_capacity','utilization','yield_rate','operating_days']};
 const labels={daily_visitors:'日均进店客流',conversion:'成交转化率（0至1）',operating_days:'本期间营业天数',tables:'桌数',turns_per_day:'每日翻台次数',guests_per_table:'每桌平均人数',daily_capacity:'日设计产能',utilization:'产能利用率（0至1）',yield_rate:'良品率（0至1）'};
 const cashLabels={volume:'交易量',unit_price:'单位净收入',variable_cost_per_unit:'单位现金变动成本',fixed_cost:'现金固定费',expansion_cost:'扩容新增经营费',tax_cash:'现金税费',maintenance_capex:'维护资本支出',growth_capex:'扩张资本支出',working_capital_increase:'营运资金增加（回收负数）',financing_cash_flow:'融资净流入（偿还负数）'};
 const make=(tag,text)=>{const el=document.createElement(tag);if(text!=null)el.textContent=String(text);return el;};
 const finite=v=>typeof v==='number'&&Number.isFinite(v);
 const amount=v=>finite(v)?(Object.is(v,-0)?0:v).toLocaleString('zh-CN',{maximumFractionDigits:2}):'缺失/不可计算';
 function field(host,label,value,set,change,numeric=false){const box=make('label'),el=make('input');box.append(make('span',label));el.type=numeric?'number':'text';if(numeric)el.step='any';el.value=value??'';el.oninput=()=>{set(numeric?(el.value===''?null:Number(el.value)):el.value);change();};box.append(el);host.append(box);return el;}
 function select(host,label,value,options,set){const box=make('label'),el=make('select');box.append(make('span',label));for(const [v,text] of options){const o=make('option',text);o.value=v;el.append(o);}el.value=value||'';el.onchange=()=>set(el.value);box.append(el);host.append(box);return el;}
 function source(host,data,change){data.source||={kind:'assumption'};const s=data.source,d=make('details');d.append(make('summary','原文或假设依据（仍需核验）'));
  select(d,'数值性质',s.kind||'assumption',[['assumption','研究假设（未核验）'],['reported','用户提供披露值（须有原文）']],v=>{s.kind=v;change();});
  for(const [key,label] of [['source','来源链接或文件页码'],['date','来源期间或日期'],['quote','支持这些数值的原文'],['note','假设依据与限制']])field(d,label,s[key],v=>s[key]=v,change);host.append(d);
 }
 function stageEditor(host,state,key,changed){
  if(state.company.template==='financial')return;
  let data=state.operating_detail?.stages?.[key]||{scope:{},costs:[],complete:{},driver:{mode:'',values:{}}};
  data.scope||={};data.costs||=[];data.complete||={};data.driver||={mode:'',values:{}};data.driver.values||={};
  const activate=()=>{state.operating_detail||={};state.operating_detail.stages||={};state.operating_detail.stages[key]=data;changed();};
  const area=make('details');area.dataset.businessStageDetail=key;area.append(make('summary',names[key]+' · 成本明细与经营驱动'));const body=make('div');area.append(body);host.append(area);
  function render(){body.replaceChildren();const stage=state.stages[key];body.append(make('p','明细只作核对，不自动覆盖下方UE。变动成本按每笔、固定费按本阶段期间；税费、资本投入和扩容经营费不要重复列入。'));
   body.append(make('p','已确认口径：'+(data.scope.period||'未确认期间')+' · '+(data.scope.currency||'未确认币种')+' · '+(data.scope.unit||'未确认交易单位')));
   const bind=make('button','确认'+names[key]+'明细口径（不换算数值）');bind.type='button';bind.onclick=()=>{data.scope=Object.fromEntries(['period','currency','unit'].map(k=>[k,stage[k]||'']));activate();render();};body.append(bind);
   data.costs.forEach((row,i)=>{const card=make('section');card.className='business-detail-row';card.append(make('h4','成本项目 '+(i+1)));field(card,'项目名称',row.name,v=>row.name=v,activate);
    select(card,'成本归属',row.kind||'unit_variable',[['unit_variable','每笔现金变动成本'],['period_fixed','期间现金固定费']],v=>{row.kind=v;activate();});
    field(card,'金额（沿用本阶段口径）',row.amount,v=>row.amount=v,activate,true);source(card,row,activate);
    const remove=make('button','移除此成本项目');remove.type='button';remove.onclick=()=>{data.costs.splice(i,1);activate();render();};card.append(remove);body.append(card);});
   const add=make('button','增加'+names[key]+'成本项目');add.type='button';add.disabled=data.costs.length>=24;add.onclick=()=>{data.costs.push({name:'',kind:'unit_variable',amount:null,source:{kind:'assumption'}});activate();render();};body.append(add);
   for(const [kind,label] of [['unit_variable','确认已列全每笔现金变动成本（否则仅为小计）'],['period_fixed','确认已列全期间现金固定费（否则仅为小计）']]){const box=make('label'),check=make('input');check.type='checkbox';check.checked=Boolean(data.complete[kind]);check.onchange=()=>{data.complete[kind]=check.checked;activate();};box.append(check,make('span',label));body.append(box);}
   body.append(make('h4','由经营驱动推导交易量'));
   select(body,'驱动模板',data.driver.mode,[['','不启用驱动推导'],['retail','零售：客流×转化×营业天数（订单）'],['restaurant','餐饮：桌数×翻台×人数×营业天数（人次）'],['manufacturing','制造：日产能×利用率×良品率×营业天数（件）']],v=>{data.driver.mode=v;activate();render();});
   for(const f of driverFields[data.driver.mode]||[])field(body,labels[f],data.driver.values[f],v=>data.driver.values[f]=v,activate,true);
   if(data.driver.mode)source(body,data.driver,activate);
   body.append(make('p','先点击本地计算查看小计、原UE差额和缺口。要替换UE输入，须在结果中单独确认。'));
  }render();
 }
 function cashEditor(host,state,changed){
  if(state.company.template==='financial')return;
  let data=state.operating_detail?.cash_path||{currency:state.company.currency||'',unit:state.company.unit||'',opening_cash:null,initial_investment:null,rows:[]};data.rows||=[];
  const activate=()=>{state.operating_detail||={};state.operating_detail.cash_path=data;changed();};
  const area=make('details');area.dataset.businessCashEditor='';area.append(make('summary','四 · 逐月动态现金路径（独立输入，不插值）'));const body=make('div');area.append(body);host.append(area);
  function render(){body.replaceChildren();body.append(make('p','逐月填写当前、盈亏平衡或终局条件。缺月、缺数不接续累计；税、投入和融资无发生须明确填0。融资不算项目回本，不生成IRR。'));
   for(const [f,label] of [['currency','路径币种（不自动换算）'],['unit','路径交易单位'],['opening_cash','路径开始现金（扣本次期初投入前）'],['initial_investment','本次期初现金投入（已发生勿重复扣）']])field(body,label,data[f],v=>data[f]=v,activate,['opening_cash','initial_investment'].includes(f));
   const initial={source:data.initial_source||{kind:'assumption'}};source(body,initial,()=>{data.initial_source=initial.source;activate();});
   data.rows.forEach((row,i)=>{const card=make('section');card.className='business-detail-row';card.dataset.cashRow=String(i);card.append(make('h4','路径月份 '+(i+1)));field(card,'月份（YYYY-MM）',row.month,v=>row.month=v,activate);
    select(card,'该月经营状态',row.stage,[['','请选择状态'],['current','当前条件'],['breakeven','盈亏平衡条件'],['mature','终局/成熟条件']],v=>{row.stage=v;activate();});
    const copy=make('button','明确沿用所选月度阶段参数');copy.type='button';copy.onclick=()=>{const stage=state.stages[row.stage];if(!stage||!/^\d{4}-(0[1-9]|1[0-2])$/.test(stage.period||'')){note.textContent='只可沿用明确YYYY-MM月度阶段；年度成本不能直接当月度成本。';return;}if(stage.currency!==data.currency||stage.unit!==data.unit){note.textContent='阶段与路径币种/单位不同，请先核对，不自动换算。';return;}for(const f of Object.keys(cashLabels))if(f in stage)row[f]=stage[f];row.source={kind:'assumption',source:'明确沿用'+names[row.stage]+'阶段 '+stage.period,note:'本月条件假设，非已实现数据；扩容经营费、扩张资本支出及融资另填；没有自动年化或插值。'};activate();render();};const note=make('p','复制会显式替换本月对应参数，属于条件沿用；扩容费、扩张投入、融资仍须逐项填写。');card.append(copy,note);
    const grid=make('div');grid.className='business-detail-fields';for(const [f,label] of Object.entries(cashLabels))field(grid,label,row[f],v=>row[f]=v,activate,true);card.append(grid);source(card,row,activate);
    const remove=make('button','移除此月份');remove.type='button';remove.onclick=()=>{data.rows.splice(i,1);activate();render();};card.append(remove);body.append(card);});
   const add=make('button','增加一个现金路径月份');add.type='button';add.disabled=data.rows.length>=60;add.onclick=()=>{data.rows.push({month:'',stage:'',source:{kind:'assumption'}});activate();render();};body.append(add);
  }render();
 }
 function applyDerived(state,result,key){
  const a=result.operating_detail?.stages?.[key],input=result.input;
  if(!a?.scope_ok||input?.company?.code!==state.company.code||input.company.report_version!==state.company.report_version)throw Error('明细结果不属于当前公司/报告或口径未确认');
  const stage=state.stages[key],original=input.stages[key];
  if(['period','currency','unit','assumptions'].some(k=>String(stage[k]||'').trim()!==String(original[k]||'').trim())||['volume','unit_price','variable_cost_per_unit','fixed_cost','cash_investment','periods_per_year','maintenance_capex','tax_cash','working_capital_increase','capacity_units','expansion_base_volume','step_volume','step_fixed_cost'].some(k=>(stage[k]??null)!==(original[k]??null)))throw Error('阶段参数已变化，请先重新计算');
  const scope=state.operating_detail?.stages?.[key]?.scope;
  if(!scope||!['period','currency','unit'].every(k=>scope[k]&&String(scope[k]).trim()===String(stage[k]||'').trim()))throw Error('当前明细口径已变化，请重新核对');
  const entries=Object.entries(a.derived||{}).filter(([k,v])=>['volume','variable_cost_per_unit','fixed_cost'].includes(k)&&finite(v)&&v>=0);
  for(const [field,value] of entries){stage[field]=value;state.sources||={};state.sources['stages.'+key+'.'+field]={kind:'assumption',source:'经营明细底稿 '+result.content_hash,note:'用户明确应用条件推导；原始明细、来源和覆盖确认另存，并未独立核验。'};}
  return entries.length;
 }
 function table(host,headers,rows){const wrap=make('div');wrap.className='business-detail-table';wrap.tabIndex=0;wrap.setAttribute('role','region');wrap.setAttribute('aria-label',headers[0]==='月份'?'逐月现金数值（可横向滚动）':'成本明细（可横向滚动）');const t=make('table'),head=make('tr');for(const h of headers)head.append(make('th',h));t.append(head);for(const row of rows){const tr=make('tr');for(const cell of row)tr.append(make('td',cell));t.append(tr);}wrap.append(t);host.append(wrap);}
 function cashChart(host,path){
  if(!path.rows?.some(r=>finite(r.cash_balance)))return;
  const svg=(tag,attrs,text)=>{const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs||{}))n.setAttribute(k,String(v));if(text!=null)n.textContent=String(text);return n;};
  const values=path.rows.flatMap(r=>[r.cash_balance,r.cumulative_project_cash]).filter(finite),lo=Math.min(0,...values),hi=Math.max(1,...values),y=v=>180-(v-lo)/(hi-lo||1)*150,x=i=>55+i*530/Math.max(1,path.rows.length-1);
  const plot=svg('svg',{viewBox:'0 0 640 235',role:'img','aria-label':'逐月现金余额与累计项目现金；断档不连接'});plot.append(svg('line',{x1:50,x2:595,y1:y(0),y2:y(0),stroke:'#bac8df'}));
  for(const [field,color] of [['cash_balance','#456bc1'],['cumulative_project_cash','#8b6bb1']]){let d='';path.rows.forEach((r,i)=>{if(!finite(r[field])){d='';return;}const prior=i&&finite(path.rows[i-1][field]);plot.append(svg('path',{d:(prior?'M'+x(i-1)+' '+y(path.rows[i-1][field])+' L':'M')+x(i)+' '+y(r[field]),stroke:color,fill:'none','stroke-width':2}));const p=svg('circle',{cx:x(i),cy:y(r[field]),r:3,fill:color});p.append(svg('title',{},r.month+' '+(field==='cash_balance'?'现金余额':'累计项目现金')+' '+amount(r[field])));plot.append(p);});}
  for(const [v,yy] of [[hi,25],[lo,185]])plot.append(svg('text',{x:0,y:yy,'font-size':11},amount(v)));
  if(path.rows.length){plot.append(svg('text',{x:50,y:215,'font-size':11},path.rows[0].month),svg('text',{x:590,y:215,'font-size':11,'text-anchor':'end'},path.rows.at(-1).month));}
  host.append(plot,make('p','蓝线：现金余额（含已填融资）；紫线：累计项目现金（不含融资）。均为月末条件值；不跨缺失月份连线。'));
 }
 function bridgeData(result,key){
  const detail=result.operating_detail?.stages?.[key],stage=result.input?.stages?.[key],metrics=result.ue?.[key]?.metrics;
  if(!detail?.scope_ok||!metrics||detail.reconciliation?.length!==2||!detail.reconciliation?.every(r=>r.complete&&finite(r.difference)&&Math.abs(r.difference)<1e-8))return null;
  const revenue=metrics.revenue,variable=stage.volume*stage.variable_cost_per_unit,fixed=stage.fixed_cost,extra=metrics.step_fixed_cost,profit=metrics.operating_profit;
  if(![revenue,variable,fixed,extra,profit].every(finite)||Math.abs(revenue-variable-fixed-extra-profit)>Math.max(1,Math.abs(revenue))*1e-9)return null;
  return {currency:stage.currency,period:stage.period,bars:[{label:'净收入',start:0,end:revenue,value:revenue},{label:'现金变动成本',start:revenue,end:revenue-variable,value:-variable},{label:'现金固定费',start:revenue-variable,end:revenue-variable-fixed,value:-fixed},{label:'扩容经营费',start:revenue-variable-fixed,end:profit,value:-extra},{label:'现金经营利润',start:0,end:profit,value:profit}]};
 }
 function bridgeChart(host,result,key){
  const data=bridgeData(result,key);if(!data){host.append(make('p','成本明细未完整覆盖、尚未与UE输入核对一致或UE未可计算，暂不画成本利润瀑布图。'));return;}
  const svg=(tag,attrs,text)=>{const el=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs||{}))el.setAttribute(k,String(v));if(text!=null)el.textContent=String(text);return el;};
  const lo=Math.min(0,...data.bars.flatMap(b=>[b.start,b.end])),hi=Math.max(1,...data.bars.flatMap(b=>[b.start,b.end])),y=v=>185-(v-lo)/(hi-lo||1)*145;
  const plot=svg('svg',{viewBox:'0 0 640 245',role:'img','aria-label':names[key]+'成本利润瀑布图，'+data.period+'，'+data.currency});plot.append(svg('line',{x1:35,x2:620,y1:y(0),y2:y(0),stroke:'#b9c7dd'}));
  data.bars.forEach((b,i)=>{const x=45+i*116,top=Math.min(y(b.start),y(b.end)),height=Math.max(1,Math.abs(y(b.start)-y(b.end)));plot.append(svg('rect',{x,y:top,width:66,height,fill:i===0?'#5479c9':i===4?'#8a6cb3':'#a5b9dd'}),svg('text',{x:x+33,y:top-8,'text-anchor':'middle','font-size':12},amount(b.value)),svg('text',{x:x+33,y:215,'text-anchor':'middle','font-size':11},b.label));});
  host.append(plot,make('p','同期间现金经营口径 · '+data.currency+'。不含税费、资本支出和营运资金；不是净利润/FCFF，不代表所填销量可实现。'));
 }
 function render(host,result,callbacks){
  const detail=result.operating_detail;if(!detail)return;
  const area=make('section');area.className='business-detail-result';area.append(make('h3','成本、经营驱动与动态现金路径'));
  if(detail.status==='not_applicable'){area.append(make('p',detail.reason));host.append(area);return;}
  for(const key of Object.keys(names)){const a=detail.stages[key],input=result.input.operating_detail.stages[key],card=make('details');card.open=key==='current';card.append(make('summary',names[key]+' · 明细核对结果'),make('p','明细口径：'+(input.scope.period||'未确认期间')+' · '+(input.scope.currency||'未确认币种')+' · '+(input.scope.unit||'未确认交易单位')+'；UE口径：'+result.input.stages[key].period+' · '+result.input.stages[key].currency+' · '+result.input.stages[key].unit));
   table(card,['成本项目','归属','金额','来源状态'],input.costs.map(c=>[c.name||'名称未填',c.kind==='unit_variable'?'每笔现金变动':'期间现金固定',amount(c.amount),c.source.verification]));
   for(const row of a.reconciliation)card.append(make('p',({variable_cost_per_unit:'每笔现金变动成本',fixed_cost:'期间现金固定费'})[row.field]+'：明细小计 '+amount(row.subtotal)+'；UE原输入 '+amount(row.base_value)+'；差额 '+amount(row.difference)+'；'+(row.complete?'已确认完整覆盖，来源仍待核验':'未确认完整覆盖，不应用小计')));
   if(a.driver_formula)card.append(make('p','驱动公式：'+a.driver_formula+' = '+amount(a.driver_volume)+' '+result.input.stages[key].unit));
   for(const gap of a.issues)card.append(make('p','待核对：'+gap));
   card.append(make('p',a.note));bridgeChart(card,result,key);
   if(Object.keys(a.derived).length){const box=make('label'),check=make('input');check.type='checkbox';box.append(check,make('span','我确认以这些条件值替换本阶段对应输入（不是核验数据）'));const button=make('button','应用'+names[key]+'明细/驱动到UE输入');button.type='button';button.disabled=true;check.onchange=()=>button.disabled=!check.checked;button.onclick=()=>{if(!check.checked||!callbacks.isCurrent())return;try{applyDerived(callbacks.state(),result,key);callbacks.applied(key);}catch(e){error.textContent=e.message;}};const error=make('p');card.append(box,button,error);}area.append(card);
  }
  const cash=detail.cash_path,section=make('section');section.append(make('h4','逐月现金路径 · '+(result.input.operating_detail.cash_path.currency||'币种未填')),make('strong',({calculated_with_assumptions:'按所填条件计算，数据与可实现性仍待核验',partial:'仍有缺月、缺数或口径问题，完整累计结论未生成',empty:'尚未填写，不自动插值'})[cash.status]||'状态待核对'),make('p',cash.formula||''),make('p',cash.note||''));
  cashChart(section,cash);table(section,['月份','经营状态','项目现金近似','融资净流入','现金余额','累计项目现金'],cash.rows.map(r=>[r.month,names[r.stage]||'未指定',amount(r.project_cash_flow),amount(r.financing_cash_flow),amount(r.cash_balance),amount(r.cumulative_project_cash)]));
  const s=cash.summary||{};if(cash.status==='calculated_with_assumptions')section.append(make('p','期末现金 '+amount(s.ending_cash)+'；期初/月末可见资金缺口（不含月内峰值） '+amount(s.peak_funding_gap)+'；首次项目收回投入月份 '+(s.first_project_recovery_month||'所填路径内未达到/期初投入为0，不定义回本月份')+'；首次收回后再度为负：'+(s.reversed_after_recovery?'是':'否')));
  for(const gap of cash.issues)section.append(make('p','缺口：'+gap));area.append(section);host.append(area);
 }
 global.IDOSBusinessDetail={stageEditor,cashEditor,render,applyDerived,bridgeData};
 if(typeof module!=='undefined'&&module.exports)module.exports=global.IDOSBusinessDetail;
})(typeof window!=='undefined'?window:globalThis);
