/* A company/version-bound business model. Calculations never call an LLM. */
(function(global){'use strict';
 const make=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=String(text);return n;};
 const stageNames={current:'当前状态',breakeven:'盈亏平衡条件',mature:'成熟状态'};
 const canvasNames={customer_segments:'客户细分',value_proposition:'价值主张',channels:'渠道',customer_relationships:'客户关系',revenue_streams:'收入来源',key_resources:'关键资源',key_activities:'关键活动',key_partners:'关键合作伙伴',cost_structure:'成本结构'};
 const stageFields={volume:'期间交易量',unit_price:'每笔净收入',variable_cost_per_unit:'每笔变动成本',fixed_cost:'期间固定费用',cash_investment:'初始现金投入',periods_per_year:'每年期间数（月填12）',maintenance_capex:'期间维护资本支出',tax_cash:'期间现金税',working_capital_increase:'期间营运资金增加',capacity_units:'期间交易容量上限',expansion_base_volume:'扩容前交易量上限',step_volume:'每次扩容增加交易容量',step_fixed_cost:'每次扩容增加固定费'};
 const marketFields={customers:'目标客户数量',frequency:'每客户在测算期间购买次数',net_spend:'每次净收入',serviceable_ratio:'可服务比例（0至1）',som_share:'目标市场份额（0至1）',capacity_revenue:'渠道或产能收入上限'};
 const finite=value=>typeof value==='number'&&Number.isFinite(value);
 const amount=value=>finite(value)?value.toLocaleString('zh-CN',{maximumFractionDigits:2}):'待补输入';
 // Same cash operating profit and expansion-step convention as business_research._steps/_stage.
 // This only draws a conditional profile; saved calculations remain the authority.
 function profitAt(stage,volume){
  if(!stage||!finite(volume)||volume<0||!['unit_price','variable_cost_per_unit','fixed_cost'].every(key=>finite(stage[key])&&stage[key]>=0))return null;
  const extra=stage.step_fixed_cost;
  if(extra==null&&['expansion_base_volume','step_volume'].some(key=>stage[key]!=null))return null;
  let added=0;
  if(extra!=null&&extra!==0){if(!finite(extra)||extra<0||!finite(stage.expansion_base_volume)||stage.expansion_base_volume<0||!finite(stage.step_volume)||stage.step_volume<=0)return null;added=Math.max(0,Math.ceil((volume-stage.expansion_base_volume)/stage.step_volume))*extra;}
  const value=volume*(stage.unit_price-stage.variable_cost_per_unit)-stage.fixed_cost-added;
  return finite(value)&&Math.abs(value)<=1e30?value:null;
 }
 function profitCurve(stage,metrics={}){
  if(!stage||!stage.currency||!stage.unit||!stage.period)return {reason:'先补齐经营期间、币种和经济单位，再查看条件曲线。'};
  if(profitAt(stage,0)==null)return {reason:'单位收入、变动成本、固定费或扩容规则未齐，暂不绘制利润曲线。'};
  if(finite(metrics.operating_profit)&&finite(stage.volume)){const check=profitAt(stage,stage.volume);if(check==null||Math.abs(check-metrics.operating_profit)>Math.max(1,Math.abs(check))*1e-8)return {reason:'保存利润与当前绘图规则不一致，请重新计算并核对公式。'};}
  const cap=finite(stage.capacity_units)?stage.capacity_units:null,threshold=finite(metrics.breakeven_volume)?metrics.breakeven_volume:null;
  const anchors=[stage.volume,threshold].filter(value=>finite(value)&&value>0),desired=anchors.length?Math.max(...anchors)*1.25:cap;
  const end=cap!=null?Math.min(desired??cap,cap):desired;
  if(!finite(end)||end<=0)return {reason:'缺少有效交易量、盈亏平衡量或产能范围，暂不选择任意横轴。'};
  const boundaries=[];
  if(stage.step_fixed_cost){const base=stage.expansion_base_volume,block=stage.step_volume;let first=Math.max(0,Math.ceil((0-base)/block));for(let n=first;n<first+82;n++){const q=base+n*block;if(q>=end)break;if(q>=0)boundaries.push(q);}if(boundaries.length>80)return {reason:'此范围包含过多扩容台阶，暂不画简化曲线，请缩小经营数量范围。'};}
  const cuts=[0,...boundaries.filter(q=>q>0),end],segments=[];
  for(let i=0;i<cuts.length-1;i++){
   const a=cuts[i],b=cuts[i+1],epsilon=Math.max(1e-9,end*1e-10),start=i>0||boundaries.includes(0)?Math.min(b,a+epsilon):a;
   segments.push([{volume:start,profit:profitAt(stage,start)},{volume:b,profit:profitAt(stage,b)}]);
  }
  if(segments.some(line=>line.some(point=>!finite(point.profit))))return {reason:'此范围的经营利润计算溢出，请核对数量级后再绘图。'};
  const current=finite(stage.volume)&&stage.volume<=end?{volume:stage.volume,profit:profitAt(stage,stage.volume)}:null;
  return {segments,end,capacity:cap,threshold,current,currentBeyondCapacity:finite(stage.volume)&&cap!=null&&stage.volume>cap,
   note:cap==null?'未填产能上限；图示仅为条件计算，不能确认可实现。':'曲线仅绘至本次范围内的可行产能；新增固定费在扩容处跳升。'};
 }
 function marketBars(result){
  const input=result?.input?.market||{},metrics=result?.market?.metrics||{};
  if(result?.market?.status==='not_applicable')return {reason:result.market.reason};
  if(!input.currency||!input.period||!input.boundary||input.revenue_basis!=='net_revenue')return {reason:'补齐市场边界、年度、币种和净收入口径后，才绘制同尺度市场图。'};
  const labels={TAM:'潜在市场 TAM',SAM:'可服务市场 SAM',demand_SOM:'份额假设对应收入',SOM:'受供给约束 SOM'};
  const rows=Object.entries(labels).filter(([key])=>finite(metrics[key])&&metrics[key]>=0).map(([key,label])=>({key,label,value:metrics[key]}));
  const max=Math.max(0,...rows.map(row=>row.value));
  return {rows:rows.map(row=>({...row,percent:max?row.value/max*100:0})),currency:input.currency,period:input.period,boundary:input.boundary,target:input.target_year,capacity:input.capacity_revenue,reason:rows.length?'':'尚无可计算的市场规模；未用零填补缺项。'};
 }
 function mount(host,options={}){
 if(!host)throw Error('缺少经营工作区容器');
 let destroyed=false;
 host.classList.add('business-workspace');
 host.innerHTML='<summary>经营模型 · 商业画布、市场规模与三个 UE 状态</summary>\n <p data-business-control="businessStatus" role="status"></p>\n <div class="business-actions"><label>经营研究版本<select data-business-control="businessVersions"><option value="">新建经营研究</option></select></label></div>\n <section data-business-control="businessEmpty" class="business-empty"><h3>先建立单位经营假设，再看盈亏与市场约束</h3><p>本报告尚未选择已保存的经营模型。展开下方“修改研究假设”，填写同期间的交易量、收入、成本与来源；集团财务仅作参考，不代替单店或单客户输入。</p></section>\n <div data-business-control="businessResult" class="markdown"></div>\n <details data-business-control="businessEditorPanel" class="business-editor-panel"><summary>修改研究假设 · 商业画布、三个 UE 与市场规模</summary><div data-business-control="businessEditor"></div><div class="business-actions"><button data-business-control="businessCalculate" type="button">计算并检查假设</button><button data-business-control="businessSave" type="button">计算并保存经营版本</button></div></details>\n <p class="muted">UE采用现金经营成本口径，期间现金经营利润不等同财报营业利润；期间经营现金近似不是完整FCFF，静态回本期不含完整现金时序。集团财务仅供参考，不代替单店、单客输入。主报告导出经营摘要；完整报告包含画布、输入、公式与来源。</p>\n <div class="business-actions"><button data-business-export="html" disabled>导出含经营模型 HTML</button><button data-business-export="pdf" disabled>导出含经营模型 PDF</button><button data-business-export="docx" disabled>导出含经营模型 Word</button></div>';
 const draftStore=global.IDOSBusinessDraft?.create(()=>global.sessionStorage);
 let draftScope=null,draftBase=null,cleanInput=null,cleanSaved=null,dirty=false;
 let state=null,sequence=0,lastResult=null,saved=null,references=[],operatingReferences=[],editRevision=0,busy=null,operation=0;
 let plotObservers=[];
 const root=()=>host;
 const $=id=>host.querySelector('[data-business-control="'+id+'"]');
 const draftPanel=make('div'),draftInfo=make('p'),restoreDraft=make('button','恢复本份经营草稿'),clearDraft=make('button','清除本份经营草稿');
 draftPanel.className='business-draft-panel';draftInfo.setAttribute?.('role','status');draftInfo.dataset.businessControl='businessDraftStatus';restoreDraft.dataset.businessControl='businessDraftRestore';clearDraft.dataset.businessControl='businessDraftClear';
 restoreDraft.type=clearDraft.type='button';restoreDraft.hidden=clearDraft.hidden=true;draftPanel.append(draftInfo,restoreDraft,clearDraft);$('businessStatus').after?.(draftPanel);
 // Minimal DOM test doubles do not implement after(); the real browser does.
 if(!draftPanel.parentNode&&!$('businessStatus').after)host.append(draftPanel);
 const copy=value=>JSON.parse(JSON.stringify(value));
 function draftNotice(message){draftInfo.textContent=message;}
 function rememberDraft(){
  if(!dirty||!state||!draftScope||!draftStore)return;
  const result=draftStore.save(draftScope,state,draftBase);clearDraft.hidden=false;restoreDraft.hidden=true;
  draftNotice(result.persisted?'未保存经营草稿已在本标签页暂存；按公司、基础报告、财报期间及财报币种隔离。草稿未核验，不会自动计算或保存版本。':'无法暂存经营草稿，当前输入仍在；刷新或离页前请复制输入或手动保存经营版本。');
 }
 function offerDraft(automatic=false){
  if(!draftStore||!draftScope)return false;
  const pending=draftStore.read(draftScope);restoreDraft.hidden=clearDraft.hidden=pending.status!=='draft';
  if(pending.status==='unavailable'){draftNotice('经营草稿无法读取或格式不兼容；没有替换输入，请检查本标签页存储。');return false;}
  if(pending.status!=='draft'){draftNotice('未保存输入仅在本标签页暂存，需手动保存为经营版本；草稿不是已核验数据。');return false;}
  if(!automatic){draftNotice('本份报告另有未保存经营草稿。恢复草稿不会覆盖历史版本或自动计算；当前冻结结果保持原样。');return false;}
  state=pending.input;draftBase=pending.baseVersion;dirty=true;editRevision++;saved=null;lastResult=null;options.onSelect?.(null);
  $('businessVersions').value='';releasePlots();$('businessResult').replaceChildren();editor();host.open=true;$('businessEditorPanel').open=true;
  showEmpty('已恢复未保存经营草稿；请核对来源、期间和币种，再手动计算或保存版本。');host.querySelectorAll('[data-business-export]').forEach(b=>b.disabled=true);
  $('businessStatus').textContent='已恢复未保存经营草稿；未自动计算或保存，数据仍未核验。';restoreDraft.hidden=true;
  draftNotice('草稿已恢复；包含原文、成本明细、驱动模板和逐月路径，不含已保存状态或计算结果。');return true;
 }
 restoreDraft.onclick=()=>{if(!busy&&!dirty)offerDraft(true);};
 clearDraft.onclick=async()=>{if(busy||!draftScope||!draftStore)return;const result=draftStore.finish(draftScope,'discarded');dirty=false;draftBase=cleanSaved;restoreDraft.hidden=clearDraft.hidden=true;
  if(cleanSaved){await openVersion(cleanSaved);}else if(cleanInput){state=copy(cleanInput);saved=null;lastResult=null;editRevision++;editor();releasePlots();$('businessResult').replaceChildren();$('businessVersions').value='';showEmpty('本份经营草稿已清除；已保存的历史版本与其他公司草稿未改变。');$('businessStatus').textContent='已清除本份经营草稿；当前为新建经营研究，尚未计算或保存。';}
  draftNotice(result.persisted?'本份经营草稿已清除；历史版本、其他公司和报告草稿未改变。':'本页草稿已清除，但浏览器未能更新暂存状态；刷新后请先核对，历史版本未改变。');};
 const syncBusy=()=>{if(destroyed)return;draftPanel.hidden=!state;for(const id of ['businessCalculate','businessSave'])$(id).disabled=!state||busy!==null;restoreDraft.disabled=clearDraft.disabled=!state||busy!==null;};
 const beginBusy=()=>{busy=++operation;syncBusy();return busy;};
 const finishBusy=token=>{if(busy===token){busy=null;syncBusy();}};
 syncBusy();
 async function api(path,p){const response=await fetch('/api/business'+path,p===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});const result=await response.json();if(!response.ok)throw Error(result.detail||'经营模型未能完成');return result;}
 function releasePlots(){for(const observer of plotObservers)observer.disconnect();plotObservers=[];}
 function showEmpty(message){$('businessEmpty').hidden=false;if(message)$('businessEmpty').replaceChildren(make('h3','经营模型待计算'),make('p',message));}
 function markDirty(){editRevision++;dirty=true;options.onSelect?.(null);lastResult=null;saved=null;$('businessVersions').value='';$('businessStatus').textContent='输入已改变，当前为未保存的研究假设；请重新计算或保存新版本。';releasePlots();const out=$('businessResult');if(out)out.replaceChildren();showEmpty('输入已改变，请点击“计算并检查假设”查看新结果；之前保存的版本仍可从版本目录读取。');host.querySelectorAll('[data-business-export]').forEach(b=>b.disabled=true);rememberDraft();}
 function input(parent,label,value,change,{numeric=false,textarea=false}={}){const box=make('label'),caption=make('span',label),field=make(textarea?'textarea':'input');if(!textarea){field.type=numeric?'number':'text';if(numeric)field.step='any';}field.value=value??'';field.placeholder=numeric?'缺失，暂不计算':'填写依据或保留研究缺口';field.oninput=()=>{change(numeric?(field.value===''?null:Number(field.value)):field.value);markDirty();};box.append(caption,field);parent.append(box);return field;}
 function sourceEditor(parent,path){const source=state.sources[path]||{kind:'assumption',source:'',date:'',note:''};state.sources[path]=source;const d=make('details'),summary=make('summary','数值性质与来源');d.append(summary);const label=make('label','性质'),select=make('select');for(const [key,name] of [['assumption','研究假设（非已披露事实）'],['reported','披露值（须填来源及原文）']]){const o=make('option',name);o.value=key;select.append(o);}select.value=source.kind||'assumption';select.onchange=()=>{source.kind=select.value;markDirty();};label.append(select);d.append(label);input(d,'来源链接或文件页码',source.source,v=>source.source=v);input(d,'来源期间或日期',source.date,v=>source.date=v);input(d,'支持该数值的原文',source.quote,v=>source.quote=v,{textarea:true});input(d,'假设依据与限制',source.note,v=>source.note=v,{textarea:true});parent.append(d);}
 function cohortEditor(parent,key,stage){stage.cohorts||=[];const area=make('details');area.append(make('summary','分批次跟踪：成熟店、新店或不同客户群'),make('p','各批次分别计算，不将局部数据当作公司整体。下列成本与交易量必须对应本批次。'));
  stage.cohorts.forEach((cohort,index)=>{const card=make('section');input(card,'批次名称',cohort.name,v=>cohort.name=v);for(const [field,label] of [['period','期间'],['currency','币种'],['unit','经济单位']])input(card,label,cohort[field],v=>cohort[field]=v);const fields=make('div');fields.className='business-stage-fields';for(const field of ['volume','unit_price','variable_cost_per_unit','fixed_cost','cash_investment']){const cell=make('div');input(cell,stageFields[field],cohort[field],v=>cohort[field]=v,{numeric:true});sourceEditor(cell,'stages.'+key+'.cohorts.'+index+'.'+field);fields.append(cell);}card.append(fields);const remove=make('button','移除此批次');remove.type='button';remove.onclick=()=>{const prefix='stages.'+key+'.cohorts.',next={};for(const [path,value] of Object.entries(state.sources)){if(!path.startsWith(prefix)){next[path]=value;continue;}const parts=path.slice(prefix.length).split('.'),oldIndex=Number(parts[0]);if(oldIndex===index)continue;if(oldIndex>index)parts[0]=String(oldIndex-1);next[prefix+parts.join('.')]=value;}state.sources=next;stage.cohorts.splice(index,1);markDirty();editor();};card.append(remove);area.append(card);});
  const add=make('button','增加一个经营批次');add.type='button';add.disabled=stage.cohorts.length>=12;add.onclick=()=>{stage.cohorts.push({name:'批次 '+(stage.cohorts.length+1),period:stage.period||state.company.period,currency:stage.currency||state.company.currency,unit:stage.unit||state.company.unit});markDirty();editor();};area.append(add);parent.append(area);
 }
 function editor(){const host=$('businessEditor');host.replaceChildren();state.sources||={};state.canvas||={};state.stages||={};state.market||={};if(state.notes)host.append(make('p',state.notes));if(state.company.template==='financial')host.append(make('p','本公司属于金融机构：订单式 UE 与普通产品市场测算不适用；画布可研究，数值分析需要净息差、信用成本和资本占用的专用模型。'));if(references.length){const reference=make('details');reference.append(make('summary','所选报告的集团财务参考值（不代替单位经济输入）'));const labels={revenue:'收入',net_income:'归母净利润',ocf:'经营现金流',capex:'现金资本支出',total_assets:'资产',equity:'权益'};for(const fact of references)reference.append(make('p',(labels[fact.key]||fact.key)+'：'+Number(fact.value).toLocaleString('zh-CN',{maximumFractionDigits:2})+' '+(fact.currency||'财报币种未记录')+' · '+(fact.period||'期间未记录')+' · '+fact.classification));host.append(reference);}if(operatingReferences.length){const guide=make('details');guide.append(make('summary','人工核对的经营披露线索（不代替单位输入）'),make('p','核对日不是披露日；这些材料为本次研究线索，不会回填历史报告或填入UE。按性质与按功能费用不能重复加总。'));for(const row of operatingReferences){const block=make('section'),link=make('a','原文：印刷页'+row.printed_page+' / PDF第'+row.pdf_page+'页');if(/^https?:\/\//i.test(String(row.source||''))){link.href=row.source;link.target='_blank';link.rel='noopener noreferrer';}block.append(make('h4',row.label+'：'+row.display),make('p',row.period+'；核对日 '+row.checked_at+'；披露日期未单独核对'),make('p','原文定位：'+row.quote),link,make('p',row.limitation));guide.append(block);}host.append(guide);}const identity=make('div');identity.className='business-fields';input(identity,'计算币种',state.company.currency,v=>state.company.currency=v);input(identity,'经济单位（例如：单店每月的订单）',state.company.unit,v=>state.company.unit=v);input(identity,'当前研究期间',state.company.period,v=>state.company.period=v);host.append(identity,make('p','不同经营阶段可以选不同期间，但必须使用同一经济单位与币种。零售交易量不得用集团利润率替代；盈亏平衡解是条件阈值。'));
  const canvas=make('details');canvas.append(make('summary','一 · 商业模式画布：九项可核验问题'));const grid=make('div');grid.className='business-canvas';for(const [key,title] of Object.entries(canvasNames)){const item=state.canvas[key]||{claim:'',evidence:[],variable:'',falsifier:''};state.canvas[key]=item;item.evidence||=[];const card=make('section');card.append(make('h3',title));input(card,'判断或待检验问题',item.claim,v=>item.claim=v,{textarea:true});input(card,'影响的经营变量',item.variable,v=>item.variable=v);input(card,'什么事实会推翻判断',item.falsifier,v=>item.falsifier=v);const evidence=make('details');evidence.append(make('summary','已有证据与可补充来源'));for(const row of item.evidence||[])evidence.append(make('p',typeof row==='string'?row:JSON.stringify(row)));const manual=item.evidence.find(e=>e.classification==='用户补充待核验')||{classification:'用户补充待核验',source:'',date:'',quote:''};const update=(key,value)=>{manual[key]=value;if(!item.evidence.includes(manual))item.evidence.push(manual);};input(evidence,'补充来源链接或文件页码',manual.source,v=>update('source',v));input(evidence,'补充材料日期',manual.date,v=>update('date',v));input(evidence,'补充原文（仍需核验）',manual.quote,v=>update('quote',v),{textarea:true});card.append(evidence);grid.append(card);}canvas.append(grid);host.append(canvas);
  const ue=make('details');ue.append(make('summary','二 · 当前、盈亏平衡、成熟：三个经营状态'));ue.append(make('p','成熟状态应说明目标年份、竞争与投入约束，并不默认利润更高。数值单位随经济单位变化；所有费用均应与交易量处于同一期间。'));
  for(const [key,title] of Object.entries(stageNames)){const stage=state.stages[key]||{};state.stages[key]=stage;const d=make('details');d.open=key==='current';d.append(make('summary',title));const info=make('div');info.className='business-fields';for(const [field,label] of [['period','期间'],['currency','币种'],['unit','经济单位']])input(info,label,stage[field],v=>stage[field]=v);d.append(info);global.IDOSBusinessDetail?.stageEditor(d,state,key,markDirty);const fields=make('div');fields.className='business-stage-fields';for(const [field,label] of Object.entries(stageFields)){const cell=make('div');input(cell,label,stage[field],v=>stage[field]=v,{numeric:true});sourceEditor(cell,'stages.'+key+'.'+field);fields.append(cell);}d.append(fields);input(d,'从当前到这一状态的路径、时间、投入及阻碍',stage.assumptions,v=>stage.assumptions=v,{textarea:true});cohortEditor(d,key,stage);ue.append(d);}host.append(ue);
  global.IDOSBusinessDetail?.cashEditor(host,state,markDirty);
  const market=make('details');market.append(make('summary','三 · TAM / SAM / SOM：需求、服务边界与现实能力'));market.append(make('p','TAM 是已定义品类的需求；SAM 是可服务部分；SOM 是指定期限内可现实获得的部分。当前收入单独比较；净收入不能与成交额混算。'));const info=make('div');info.className='business-fields';for(const [field,label] of [['boundary','市场边界：产品、地区、客户群'],['period','需求测算年度'],['currency','市场规模币种'],['target_year','SOM目标年份'],['competition_basis','目标份额的竞争依据'],['capability_basis','渠道、资金和执行能力依据']])input(info,label,state.market[field],v=>state.market[field]=v,{numeric:field==='target_year'});market.append(info);const fields=make('div');fields.className='business-stage-fields';for(const [field,label] of Object.entries(marketFields)){const cell=make('div');input(cell,label,state.market[field],v=>state.market[field]=v,{numeric:true});sourceEditor(cell,'market.'+field);fields.append(cell);}market.append(fields);host.append(market);if(state.company.template==='financial'){ue.hidden=true;market.hidden=true;}
  global.IDOSIndustryGrowth?.editor(host,state,markDirty);
  const method=make('p','需要改变模型定义时，先调整研究假设再核对结果。此工作区不把单位经营利润直接当作公司 FCFF，不会自动改变所选报告的估值。');method.className='muted';host.append(method);
 }
 function drawProfit(host,stage,metrics){
  const data=profitCurve(stage,metrics);host.append(make('h4','当前成本条件下：交易量变化如何影响利润'));
  if(data.reason){host.append(make('p',data.reason));return;}
  const figure=make('figure');figure.className='business-profit-figure';host.append(figure);
  const caption=make('figcaption','横轴：'+stage.unit+'交易量；纵轴：期间现金经营利润（'+stage.currency+'）。'+data.note);figure.append(caption);
  const svg=(tag,attrs={},text)=>{const n=document.createElementNS?document.createElementNS('http://www.w3.org/2000/svg',tag):document.createElement(tag);for(const [key,value] of Object.entries(attrs))n.setAttribute(key,String(value));if(text!=null)n.textContent=String(text);return n;};
  const plot=svg('svg',{role:'img','aria-label':'条件利润曲线，期间'+stage.period+'；盈亏平衡量'+amount(data.threshold)+'；产能上限'+amount(data.capacity)});figure.prepend(plot);
  let lastWidth=0;
  const redraw=()=>{const width=Math.max(260,Math.min(1100,figure.clientWidth||360));if(lastWidth===width)return;lastWidth=width;const height=290,left=66,right=18,top=16,bottom=40;plot.setAttribute('viewBox','0 0 '+width+' '+height);plot.setAttribute('width',width);plot.setAttribute('height',height);plot.replaceChildren();
   const values=[0,...data.segments.flatMap(line=>line.map(p=>p.profit))],minimum=Math.min(...values),maximum=Math.max(...values),padding=Math.max(1,(maximum-minimum)*.12),lo=minimum-padding,hi=maximum+padding;
   const x=q=>left+q/data.end*(width-left-right),y=value=>height-bottom-(value-lo)/(hi-lo)*(height-top-bottom),compact=value=>value.toLocaleString('zh-CN',{notation:'compact',maximumFractionDigits:1});
   for(let i=0;i<=3;i++){const value=lo+(hi-lo)*i/3,py=y(value);plot.append(svg('line',{x1:left,x2:width-right,y1:py,y2:py,class:'business-grid-line'}),svg('text',{x:left-7,y:py+4,'text-anchor':'end'},compact(value)));}
   plot.append(svg('line',{x1:left,x2:width-right,y1:y(0),y2:y(0),class:'business-zero-line'}));
   for(let i=0;i<=3;i++){const q=data.end*i/3;plot.append(svg('text',{x:x(q),y:height-bottom+22,'text-anchor':i===0?'start':i===3?'end':'middle'},compact(q)));}
   for(const line of data.segments)plot.append(svg('path',{d:line.map((p,index)=>(index?'L':'M')+x(p.volume)+' '+y(p.profit)).join(' '),class:'business-profit-line'}));
   if(data.threshold!=null&&data.threshold<=data.end){const px=x(data.threshold);plot.append(svg('line',{x1:px,x2:px,y1:top,y2:height-bottom,class:'business-threshold-line'}),svg('circle',{cx:px,cy:y(profitAt(stage,data.threshold)),r:4,class:'business-threshold-point'}));}
   if(data.current){const px=x(data.current.volume);plot.append(svg('circle',{cx:px,cy:y(data.current.profit),r:5,class:'business-current-point'}),svg('text',{x:px+(px>width-90?-9:9),y:y(data.current.profit)-10,'text-anchor':px>width-90?'end':'start'},'当前'));}
  };redraw();if(global.ResizeObserver){const observer=new global.ResizeObserver(redraw);observer.observe(figure);plotObservers.push(observer);}
  const annotations=make('p','盈亏平衡量：'+amount(data.threshold)+'；产能上限：'+amount(data.capacity)+(data.currentBeyondCapacity?'。当前输入量超出产能，不落在可行曲线上。':'。'));annotations.className='business-plot-note';figure.append(annotations);
 }
 function marketOverview(host,result){
  host.append(make('h3','市场规模：需求能否转为可获得收入'));const data=marketBars(result);
  if(data.reason){host.append(make('p',data.reason));return;}
  host.append(make('p',data.boundary+' · '+data.period+' · '+data.currency+'同口径净收入'));
  const bars=make('div');bars.className='business-market-bars';
  for(const row of data.rows){const line=make('div');line.className='business-market-row';const label=make('div');label.className='business-market-label';label.append(make('span',row.label),make('strong',amount(row.value)+' '+data.currency));const track=make('div');track.className='business-bar-track';const fill=make('span');fill.className='business-bar-fill business-market-'+row.key;fill.style.width=row.percent+'%';track.append(fill);line.append(label,track);bars.append(line);}host.append(bars);
  if(!data.rows.some(row=>row.key==='SOM'))host.append(make('p','可获得市场 SOM 尚未通过所需约束；未画成零，也未把份额假设当成可实现收入。'));
  const demand=data.rows.find(row=>row.key==='demand_SOM'),som=data.rows.find(row=>row.key==='SOM');
  if(demand){const chain=make('p','份额假设 '+amount(demand.value)+' → 渠道/产能上限 '+amount(data.capacity)+' → 约束后 SOM '+amount(som?.value)+' '+data.currency);chain.className='business-constraint-chain';host.append(chain);}
  host.append(make('p','同尺度长度仅表示金额；各层来自条件测算。SAM 是可服务部分，SOM 对应目标期限，均不等于当前收入。'));
 }
 function output(result){releasePlots();lastResult=result;const host=$('businessResult');host.replaceChildren();$('businessEmpty').hidden=true;$('businessEditorPanel').open=false;host.append(make('h3','三个经营状态 · 先看结果与约束'),make('p','三个独立的条件状态，不是已发生的时间趋势。金额随各自期间、经济单位和币种解释。'));
  const value=(v,ratio=false)=>v==null?'缺少输入或无法定义':typeof v==='boolean'?(v?'是':'否'):Number.isFinite(v)?(ratio?(v*100).toFixed(2)+'%':v.toLocaleString('zh-CN',{maximumFractionDigits:2})):String(v);
  if(result.industry_growth?.input?.points?.length&&!Object.values(result.ue||{}).some(s=>finite(s?.metrics?.revenue)))host.append(make('p','单位经营数据尚未填写；先展示下方行业研究，补齐数据后可计算三个UE。'));else if(result.ue?.status==='not_applicable')host.append(make('p',result.ue.reason));else{
   const cards=make('div');cards.className='business-state-cards';
   for(const [key,name] of Object.entries(stageNames)){const s=result.ue?.[key]||{},metrics=s.metrics||{},card=make('section');card.className='business-state-card';card.append(make('h4',name),make('p',(s.period||'期间缺失')+' · '+(s.currency||'币种缺失')+' · '+(s.unit||'单位缺失')));const profit=make('strong',finite(metrics.operating_profit)?amount(metrics.operating_profit)+' '+(s.currency||''):'经营利润待计算');profit.className='business-state-value';card.append(make('span','期间现金经营利润'),profit);const facts=make('dl');for(const [label,number] of [['单位贡献利润',metrics.unit_contribution],['盈亏平衡交易量',metrics.breakeven_volume],['期间现金近似',metrics.period_cash_proxy]])facts.append(make('dt',label),make('dd',amount(number)));card.append(facts);if(metrics.breakeven_within_capacity===false)card.append(make('p','盈亏平衡量超过已填产能，当前条件不可实现。'));if(s.assumptions){const d=make('details');d.append(make('summary','成立条件与投入'),make('p',s.assumptions));card.append(d);}cards.append(card);}host.append(cards);
   const units=new Set(Object.values(result.ue||{}).map(s=>s?.unit).filter(Boolean)),currencies=new Set(Object.values(result.ue||{}).map(s=>s?.currency).filter(Boolean));if(units.size>1||currencies.size>1)host.append(make('p','三个状态的经济单位或币种不同，请分别阅读，不能比较改善幅度。'));
   drawProfit(host,result.input?.stages?.current,result.ue?.current?.metrics);
   const detail=make('details');detail.append(make('summary','完整 UE 指标与条件提醒'));const table=make('table'),stages=Object.entries(stageNames).map(([key,name])=>({name,...(result.ue?.[key]||{})})),head=make('tr');for(const text of ['项目',...stages.map(s=>s.name)])head.append(make('th',text));table.append(head);for(const [key,name] of Object.entries({unit_contribution:'单位贡献利润',contribution_margin:'贡献利润率',revenue:'期间净收入',operating_profit:'期间现金经营利润',breakeven_volume:'盈亏平衡交易量',breakeven_within_capacity:'阈值是否在产能内',period_cash_proxy:'期间现金近似',cash_payback_years:'静态现金回本年数'})){const row=make('tr');row.append(make('td',name));for(const s of stages)row.append(make('td',value(s.metrics?.[key],key==='contribution_margin')));table.append(row);}detail.append(table);for(const s of stages)if(s.warnings?.length)detail.append(make('p',s.name+'：'+s.warnings.join('；')));host.append(detail);
  }
  marketOverview(host,result);
  global.IDOSIndustryGrowth?.render(host,result);
  if(result.canvas?.length){const canvas=make('details');canvas.append(make('summary','商业模式画布 · 九项判断与缺口'));const grid=make('div');grid.className='business-canvas-overview';for(const cell of result.canvas){const card=make('section');card.append(make('h4',cell.title||canvasNames[cell.key]||cell.key),make('p',cell.claim||cell.question||'尚未形成判断'),make('small',cell.status||'待核验'));grid.append(card);}canvas.append(grid);host.append(canvas);}
  const threshold=result.ue?.current?.metrics?.breakeven_volume;
  if(Number.isFinite(threshold)&&result.input?.stages?.current){const derive=make('button','按当前成本反推盈亏平衡状态');derive.type='button';derive.onclick=async()=>{const base=result.input.stages.current;state.stages.breakeven={...JSON.parse(JSON.stringify(base)),volume:threshold,cohorts:[],assumptions:'条件反推：保持当前价格、单位成本、固定费与扩张台阶规则，以连续交易量达到经营盈亏平衡。实际订单须取整并复算，阈值是否可达到须另行验证。'};for(const field of Object.keys(stageFields)){const from='stages.current.'+field,to='stages.breakeven.'+field;state.sources[to]=field==='volume'?{kind:'assumption',source:'当前经营模型的盈亏平衡条件反推',note:'由当前输入与相应台阶计算得出，不是已实现销量；输入底稿 '+result.content_hash}:JSON.parse(JSON.stringify(result.input.sources[from]||{kind:'assumption',note:'沿用当前状态的条件输入，仍待核验'}));}markDirty();editor();await calculate(false);};host.append(derive,make('p','反推沿用当前成本结构；成熟状态需要另外论证，系统不会自动填成更赚钱。'));}
  const issues=make('details');issues.append(make('summary','当前最需要补齐的问题（'+(result.issues?.length||0)+'项）'));for(const issue of (result.issues||[]).slice(0,5))issues.append(make('p',issue.message));if(result.issues?.length>5)issues.append(make('p','其余问题与各项来源见下面完整底稿。'));host.append(issues);
  global.IDOSBusinessDetail?.render(host,result,{state:()=>state,isCurrent:()=>lastResult===result&&busy===null&&!destroyed,applied:key=>{markDirty();editor();$('businessEditorPanel').open=true;$('businessStatus').textContent='已明确应用本阶段条件明细，原结果已失效，请重新计算；旧保存版本没有改写。';}});
  const full=make('details');full.append(make('summary','完整画布、敏感性、批次、公式与证据'));const body=make('div');body.className='markdown';const text=result.markdown||result.report_markdown;if(text&&window.renderChatMarkdown)window.renderChatMarkdown(body,text);else body.append(make('pre',JSON.stringify(result,null,2)));full.append(body);host.append(full);
  if(saved)host.prepend(make('p','已保存独立经营研究版本 '+saved+'；基于公司报告 '+state.company.report_version+'。所选历史报告没有被改写。'));
 }
 async function versions(preferred){const revision=editRevision,current=sequence,code=state.company.code,list=$('businessVersions'),response=await api('/history?code='+encodeURIComponent(code));if(current!==sequence||state?.company.code!==code)return;list.replaceChildren();const fresh=make('option','新建经营研究（未保存）');fresh.value='';list.append(fresh);for(const row of response.records||response.versions||response||[]){const p=row.payload||row;if(p.company?.report_version!==state.company.report_version)continue;const o=make('option',(p.created_at||row.created_at||'保存版本')+' · '+String(p.version||row.id||'').slice(0,12)+(p.company?.report_version===state.company.report_version?'':' · 不同基础报告'));o.value=row.id||p.id;list.append(o);}if(preferred&&revision===editRevision)list.value=preferred;}
 async function calculate(save){
  if(!state||busy!==null||destroyed)return;
  const inputRevision=editRevision,current=sequence,token=beginBusy();
  const active=()=>current===sequence&&busy===token&&!destroyed;
  $('businessStatus').textContent='正在本地计算…';
  try{
   const payload=await api('/calculate',{input:state,save});if(!active())return;
   if(inputRevision!==editRevision){$('businessStatus').textContent='输入已改变，旧计算结果未应用，请重新计算。';return;}
   const result=payload.result||payload.model||payload;
   if(!matchesReport(result,state.company.code,state.company.report_version))throw Error('计算返回的公司或报告版本不匹配，未应用。');
   saved=save?(payload.id||result.id||payload.record_id):null;output(result);
   if(save){dirty=false;draftBase=saved;cleanSaved=saved;cleanInput=copy(state);const cleared=draftScope&&draftStore?.finish(draftScope);restoreDraft.hidden=clearDraft.hidden=true;draftNotice(cleared?.persisted===false?'经营版本已保存，但草稿标识更新失败；刷新前请核对所选保存版本。':'经营版本已明确保存；没有把输入标记为已核验数据。');options.onSelect?.(saved);host.querySelectorAll('[data-business-export]').forEach(b=>b.disabled=!saved);try{await versions(saved);}catch(error){if(active()&&inputRevision===editRevision)$('businessStatus').textContent='经营版本已实际保存，但目录刷新失败：'+error.message+'；请先刷新或重新打开报告核对，勿重复保存。';return;}if(!active()||inputRevision!==editRevision)return;}
   $('businessStatus').textContent=save?'计算与来源已保存为独立版本；未调用 AI。':'本地计算完成；缺失输入和研究假设在结果中列明，未调用 AI。';
   $('businessResult').scrollIntoView?.({block:'start',behavior:'smooth'});
  }catch(error){if(active())$('businessStatus').textContent=error.message;}
  finally{finishBusy(token);}
 }

 async function openVersion(id){
  if(!state)return;
  rememberDraft();const baseState=state,code=state.company.code,version=state.company.report_version,current=++sequence,token=beginBusy();
  saved=null;lastResult=null;options.onSelect?.(null);
  releasePlots();showEmpty('正在读取已保存的经营条件和计算结果…');$('businessEditorPanel').open=false;
  host.querySelectorAll('[data-business-export]').forEach(b=>b.disabled=true);
  $('businessResult').replaceChildren();$('businessEditor').replaceChildren();
  $('businessStatus').textContent='正在读取保存的经营版本…';
  try{
   const response=await api('/versions/'+encodeURIComponent(id));
   if(current!==sequence||destroyed)return;
   const result=response.result||response.model||response.payload||response;
   if(!matchesReport(result,code,version))throw Error('这个经营版本不属于当前公司和基础报告，未应用。');
   state=copy(result.input);references=result.reference_facts||[];saved=id;dirty=false;draftBase=id;cleanSaved=id;editor();cleanInput=copy(state);output(result);
   host.querySelectorAll('[data-business-export]').forEach(b=>b.disabled=false);
   $('businessVersions').value=id;options.onSelect?.(saved);
   $('businessStatus').textContent='已读取冻结的经营输入和结果，没有调用 AI。';offerDraft(false);
  }catch(error){if(current===sequence&&!destroyed){state=baseState;editor();showEmpty('所选经营版本未能读取。可重新选择保存版本，或展开“修改研究假设”继续填写。');$('businessVersions').value='';$('businessStatus').textContent=error.message;}}
  finally{finishBusy(token);}
 }
 async function load(code,reportVersion,selection={}){
  rememberDraft();const current=++sequence;state=null;draftScope=null;dirty=false;draftBase=null;cleanSaved=null;cleanInput=null;restoreDraft.hidden=clearDraft.hidden=true;editRevision++;host.hidden=false;saved=null;lastResult=null;const token=beginBusy();
  releasePlots();showEmpty('正在读取本公司、本报告版本的经营线索…');$('businessEditorPanel').open=false;
  options.onSelect?.(null);$('businessStatus').textContent='正在读取所选报告可用的经营线索…';
  host.querySelectorAll('[data-business-export]').forEach(b=>b.disabled=true);
  $('businessEditor').replaceChildren();$('businessResult').replaceChildren();
  try{
   const result=await api('/default?'+new URLSearchParams({code,report_version:reportVersion}));
   if(current!==sequence||destroyed)return;
   if(!matchesReport(result.input?result:{input:result},code,reportVersion))throw Error('经营线索返回的公司或报告版本不匹配，未应用。');
   state=result.input||result;draftScope=global.IDOSBusinessDraft?.context(state,result.draft_context);references=result.reference_facts||[];operatingReferences=result.operating_references||[];editor();cleanInput=copy(state);let historyFailed=false;try{await versions();}catch(_){historyFailed=true;}
   if(current!==sequence||destroyed)return;
   if(dirty)return; // Input typed while the directory was pending owns the editor.
   if(selection.businessVersion){await openVersion(selection.businessVersion);return;}
   if(offerDraft(true))return;
   showEmpty(state.company.template==='financial'?'本公司为金融机构。订单式 UE 与普通产品市场测算不适用；可展开“修改研究假设”研究商业画布，量化需净息差、信用成本和资本占用模型。':'尚未选择保存的经营结果。展开“修改研究假设”，填写同期间的单位收入、变动成本、固定费和交易量，再点击本地计算；集团财务仅作参考。');
   $('businessStatus').textContent=historyFailed?'经营输入已就绪，但版本目录暂不可用；当前输入与草稿仍保留，可重试目录。':'已绑定所选公司与报告版本。资料线索与研究假设须核对；打开不调用 AI。';
  }catch(error){if(current===sequence&&!destroyed)$('businessStatus').textContent=error.message;}
  finally{finishBusy(token);}
 }
 $('businessCalculate').addEventListener('click',()=>calculate(false));
 $('businessSave').addEventListener('click',()=>calculate(true));
 $('businessVersions').addEventListener('change',async event=>{
  if(!state)return;const id=event.target.value;
  if(id)await openVersion(id);else await load(state.company.code,state.company.report_version);
 });
 host.querySelectorAll('[data-business-export]').forEach(button=>button.onclick=async()=>{
  if(!saved||!state)return;
  const current=sequence,format=button.dataset.businessExport,version=state.company.report_version,code=state.company.code,id=saved;
  button.disabled=true;
  try{
   const response=await fetch('/api/report-center/export?'+new URLSearchParams({code,version,format,scope:options.exportScope?.()||'main',business_version:id}));
   if(!response.ok){const p=await response.json();throw Error(p.detail||'导出失败');}
   if(current!==sequence||destroyed)return;
   const blob=await response.blob();if(current!==sequence||destroyed)return;
   const url=URL.createObjectURL(blob),a=make('a');a.href=url;a.download='IDOS_'+code+'_经营研究_'+id.slice(0,8)+'.'+format;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
   $('businessStatus').textContent='已导出基础报告与所选经营版本的组合；旧报告未覆盖。';
  }catch(error){if(current===sequence&&!destroyed)$('businessStatus').textContent=error.message;}
  finally{if(current===sequence&&!destroyed)button.disabled=!saved;}
 });
 return {load,destroy(){rememberDraft();destroyed=true;sequence++;busy=null;operation++;state=null;saved=null;releasePlots();host.replaceChildren();},getSelection(){return saved;}};
 }
 function matchesReport(result,code,version){const c=result?.input?.company;return Boolean(c&&String(c.code).toUpperCase()===String(code).toUpperCase()&&c.report_version===version);}
 global.IDOSBusinessWorkspace={mount,matchesReport,profitAt,profitCurve,marketBars};
 if(typeof module!=='undefined'&&module.exports)module.exports=global.IDOSBusinessWorkspace;
})(typeof window!=='undefined'?window:globalThis);

