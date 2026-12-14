(function (global) {
  'use strict';
  const definitions = {
    years: {label:'预测年数',unit:'年'}, growth:{label:'预测期增长',percent:true},
    terminal_growth:{label:'永续增长',percent:true}, wacc:{label:'WACC',percent:true},
    cost_equity:{label:'权益成本',percent:true}, sustainable_roe:{label:'可持续 ROE',percent:true},
    terminal_roe:{label:'期末 ROE',percent:true}, peer_pe:{label:'参考 PE',unit:'倍'},
    peer_ps:{label:'参考 PS',unit:'倍'},peer_pb:{label:'参考 PB',unit:'倍'},
    target_peg:{label:'目标 PEG',unit:'倍'},earnings_growth:{label:'盈利增长',percent:true},
    peer_ev_ebitda:{label:'参考 EV/EBITDA',unit:'倍'},fcff:{label:'规范 FCFF',unit:'财报原币'},
    forward_profit:{label:'前瞻归母净利润',unit:'财报原币'},forward_years:{label:'前瞻年数',unit:'年'},
    peer_ev_sales:{label:'参考 EV/Sales',unit:'倍'},terminal_market:{label:'终期市场规模',unit:'财报原币'},
    market_share:{label:'终期市场份额',percent:true},net_margin:{label:'终期净利率',percent:true},
    future_shares:{label:'终期摊薄股数',unit:'股'},holding_discount:{label:'控股折价',percent:true},
    corporate_cost_pv:{label:'总部成本现值',unit:'财报原币'},realizable_assets:{label:'可变现资产',unit:'财报原币'},
    total_claims:{label:'优先索偿额',unit:'财报原币'}
  };
  const modelInputs = {'路径DCF':['wacc','terminal_growth'],'Forward PE':['forward_profit','forward_years','peer_pe','cost_equity'],
    'Forward PEG':['forward_profit','forward_years','target_peg','earnings_growth','cost_equity'],'EV/Sales':['peer_ev_sales'],
    '终值倒推':['terminal_market','market_share','net_margin','future_shares','peer_pe','forward_years','cost_equity'],
    SOTP:['holding_discount','corporate_cost_pv'],rNPV:['wacc','corporate_cost_pv'],'重置成本':['realizable_assets','total_claims'],
    'PB-ROE':['sustainable_roe','cost_equity','terminal_growth'],RIM:['sustainable_roe','cost_equity','terminal_growth','terminal_roe','years'],
    DCF:['years','growth','terminal_growth','wacc','fcff'],DDM:['years','growth','terminal_growth','cost_equity'],
    PE:['peer_pe'],PS:['peer_ps'],PB:['peer_pb'],PEG:['target_peg','earnings_growth'],'EV/EBITDA':['peer_ev_ebitda']};
  const fieldLabels={price:'报价',shares:'普通股股数',revenue:'营业收入',net_income:'归母净利润',equity:'归母净资产',
    minority_equity:'少数股东权益',other_equity_instruments:'其他权益工具合计',equity_bridge_adjustment:'其他权益扣减',other_equity_distributions:'优先股股息及永续债利息',cash_for_debt_bridge:'附注核对的抵扣现金',
    ocf:'经营现金流',capex:'资本支出',fcf:'经营现金流减资本支出',fcff:'规范 FCFF',net_debt:'净债务',roe:'ROE',
    dps:'每股股息',ebitda:'EBITDA',ordinary_bvps:'普通股每股净资产',operating_ebit:'经营 EBIT',
    normalized_tax_rate:'规范税率',depreciation_amortization:'折旧摊销',delta_operating_nwc:'经营营运资本增加',
    right_of_use_additions:'使用权资产新增',interest_expense:'当期费用化利息（非未来利息或净额）',
    finance_lease_additions:'当期新增融资租赁资产（非全部租赁或期末余额）',stock_compensation:'股权激励费用',
    pretax_profit:'税前利润',income_tax_expense:'所得税费用',financial_currency:'财报币种',currency:'报价币种'};
  const percentKeys = new Set([...Object.keys(definitions).filter(k=>definitions[k].percent),'normalized_tax_rate','contract_liability_yoy']);
  const simulations = new Set(['路径DCF','DCF','DDM','PE','PB-ROE','RIM','PS','PB','PEG','EV/EBITDA']);
  const clone=value=>JSON.parse(JSON.stringify(value));
  const missing=value=>value===null||value===undefined||value===''||value==='UNKNOWN';
  function toInput(key,value){return missing(value)?'':percentKeys.has(key)?Number((Number(value)*100).toPrecision(12)):value;}
  function fromInput(key,value){const n=Number(value);if(!Number.isFinite(n))throw Error('请输入有效数字');return percentKeys.has(key)?n/100:n;}
  function reportDate(value){
    let text=String(value||'').trim().replaceAll('/','-');
    if(/^\d{8}(\d{6})?$/.test(text))text=`${text.slice(0,4)}-${text.slice(4,6)}-${text.slice(6,8)}`;
    text=text.slice(0,10);
    return /^\d{4}-\d{2}-\d{2}$/.test(text)&&!Number.isNaN(Date.parse(text))&&new Date(text).toISOString().slice(0,10)===text?text:'';
  }
  function annotateFinancialChanges(input,original,keys,metadata={}){
    const stock=clone(input),changed=keys.filter(key=>(stock[key]??null)!==(original[key]??null));
    if(!changed.length)return stock;
    if(metadata.user_supplied!==true||String(metadata.source||'').trim().length<3)throw Error('修改财务数据须填写来源 / 页码，并勾选用户提供标记。');
    const period=String(metadata.period||'');if(!/^\d{4}-\d{2}-\d{2}$/.test(period)||Number.isNaN(Date.parse(period))||new Date(period).toISOString().slice(0,10)!==period)throw Error('请填写补充数据的准确期间。');
    if(Date.parse(period)>Date.now())throw Error('实际财务期间不能在未来；预测请填写模型假设。');
    stock.field_provenance=clone(original.field_provenance||{});
    for(const key of changed){if(typeof stock[key]!=='number'||!Number.isFinite(stock[key]))throw Error('请填写有效数值；不能用空白删除已有财务字段。');
      if(key!=='price'&&original.report_date&&period!==reportDate(original.report_date))throw Error('财务修改的期间须与当前财报期末一致。');
      const ccy=key==='price'?original.currency:original.financial_currency||original.currency;
      if(!['shares','normalized_tax_rate'].includes(key)&&(!ccy||ccy==='UNKNOWN'||metadata.currency!==ccy))throw Error('补充金额须提供与当前报价 / 财报一致的币种。');
      stock.field_provenance[key]={value:stock[key],source:metadata.source.trim(),observation_period:period,unit:key==='cash_for_debt_bridge'?'元':undefined,currency:['shares','normalized_tax_rate'].includes(key)?null:ccy,kind:'USER_SUPPLIED_UNVERIFIED',status:'user_supplied_unverified',user_supplied:true};
      if(key==='price')stock.as_of=period;
      if(key==='dps'){stock.dps_currency=ccy;stock.dps_period=period;stock.dividend_basis='用户提供的年度股息，来源待核验';}
    }
    stock.user_overrides=[...new Set([...(original.user_overrides||[]),...changed])];
    stock.parent_research_pack_id=original.research_pack_id||null;
    return stock;
  }
  function element(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;}
  function mount(host,options={}) {
    let current=null,draft={},channel={},dirty=false,supplementDirty=false,busy=false,error='',revision=0,destroyed=false,model='',editModel='',controls={},fieldControls={},fieldCaptions={},selectedField='';
    const fieldDrafts=new Map();let draftScope=null;
    const draftStore=global.IDOSFieldDrafts?.create(Object.keys(fieldLabels),options.draftStorage);
    const modelRows=()=>current?.industry_valuation?.models||current?.valuation?.industry_valuation?.models||[];
    const stock=()=>current?.data||{};
    const context=()=>({code:stock().code,research_pack_id:current?.research_pack_id,
      assumptions:clone(draft),channel:clone(channel),model:model||null,editing_model:editModel||null,dirty:dirty||supplementDirty,error,busy,
      pending_field:fieldDrafts.has(selectedField)?{field:selectedField,...fieldDrafts.get(selectedField)}:null,
      pending_fields:[...fieldDrafts].map(([field,values])=>({field,...values}))});
    function notify(){options.onChange?.(context());}
    function mark(){revision++;dirty=true;error='';status.textContent='参数尚未应用，图表仍显示上一次计算。';notify();}
    const root=element('div',undefined,'ve-root');
    const title=element('h3','估值假设'),intro=element('p','比例按百分比填写，例如 9 表示 9%。修改仅在点击重算后生效。','ve-muted');
    const modelLabel=element('label','分布模型'),modelSelect=element('select');modelSelect.setAttribute('aria-label','分布模型');modelSelect.dataset.ve='model';modelLabel.append(modelSelect);
    const fields=element('div',undefined,'ve-fields'),actions=element('div',undefined,'ve-actions');
    const apply=element('button','按当前假设重算','btn primary'),reset=element('button','恢复默认并重算','btn');
    apply.type=reset.type='button';apply.dataset.ve='apply';reset.dataset.ve='reset';actions.append(apply,reset);
    const status=element('p','','ve-status');status.setAttribute('role','status');status.setAttribute('aria-live','polite');status.dataset.ve='status';
    const gaps=element('details',undefined,'ve-gaps'),gapSummary=element('summary','数据缺口与来源'),gapInfo=element('div','','ve-muted');
    const gapActions=element('div',undefined,'ve-actions'),sources=element('button','查看数据来源','btn'),models=element('button','查看可用模型','btn');
    sources.type=models.type='button';gapActions.append(sources,models);
    const sourcesBox=element('div',undefined,'ve-sources'),modelsBox=element('div',undefined,'ve-models');
    const supplement=element('div',undefined,'ve-supplement'),selection=element('select');selection.setAttribute('aria-label','要补充的缺失字段');selection.dataset.ve='field';
    const selectionLabel=element('label','选择缺失字段');selectionLabel.append(selection);
    const supplementInputs=element('div',undefined,'ve-fields');
    for(const [key,label] of Object.entries({value:'字段值（原始单位）',source:'来源、文档名称及页码',period:'数据期间 / 财报期末',currency:'金额币种（如 CNY）'})){
      const wrap=element('label'),caption=element('span',label),input=element('input');input.dataset.ve='field-'+key;input.type=key==='period'?'date':key==='value'?'number':'text';input.step='any';wrap.append(caption,input);supplementInputs.append(wrap);fieldControls[key]=input;fieldCaptions[key]=caption;
      input.oninput=()=>{rememberField();fieldStatus();};
    }
    const confirmLabel=element('label',undefined,'ve-confirm'),confirm=element('input');confirm.type='checkbox';confirm.dataset.ve='user-supplied';
    confirmLabel.append(confirm,element('span','标记为用户提供、未经独立核验的数据'));
    const save=element('button','保存补充为新快照并重算','btn primary');save.type='button';save.dataset.ve='supplement';
    const discard=element('button','清除当前字段草稿','btn');discard.type='button';discard.dataset.ve='discard-field';
    confirm.onchange=()=>{rememberField();fieldStatus();};
    const persistence=element('p','','ve-muted'),retryDrafts=element('button','重试本地保存草稿','btn');retryDrafts.type='button';retryDrafts.dataset.ve='retry-drafts';
    supplement.append(selectionLabel,supplementInputs,confirmLabel,persistence,retryDrafts,element('p','金额填写原币金额，股数填写股，不自动换算“亿 / 万”。仅补缺失项，已有数值不会被覆盖。','ve-muted'),save,discard);
    gaps.append(gapSummary,gapInfo,gapActions,sourcesBox,modelsBox,supplement);
    root.append(title,intro,modelLabel,fields,actions,status,gaps);host.replaceChildren(root);
    function persistenceStatus(){
      const info=draftStore?.state(draftScope);persistence.textContent=info?.message||'草稿本地保存不可用，当前页面输入仍保留；刷新前请先留存输入。';retryDrafts.hidden=!info?.failed;
    }
    retryDrafts.onclick=()=>{if(busy)return;if(draftStore?.retry()){for(const [key,values] of draftStore.load(draftScope))fieldDrafts.set(key,values);renderGaps();fieldStatus();}persistenceStatus();};
    function busyState(value){busy=value;for(const b of [apply,reset,save,discard,retryDrafts,modelSelect,selection,...Object.values(controls),...Object.values(fieldControls),confirm])b.disabled=value;notify();}
    function basisEditor(key){
      const evidence=draft.evidence?.[key], box=element('details',undefined,'ve-basis');
      const title=element('summary'), note=element('div',undefined,'ve-muted');
      const inputs={};
      const active=()=>draft.evidence?.[key];
      function describe(){
        const row=active();
        const sameDefault=(current?.default_assumptions||stock().default_assumptions||{})[key]===draft[key];
        if(row?.members)title.textContent='已选可比样本 · 查看或更换';
        else if(row?.source&&row.value===draft[key])title.textContent='已有依据 · 待核验';
        else if(row)title.textContent='原依据待核对';
        else title.textContent=draft[key]==null?'可补充依据':sameDefault?'与默认值相同 · 补充依据':'补充取值依据';
      }
      box.append(title,note);
      for(const [name,label] of [['basis','依据类型'],['source','来源及页码'],['as_of','资料日期'],['reason','从资料到取值的推导']]){
        const wrap=element('label',label), control=element(name==='basis'?'select':'input');
        if(name==='basis'){
          for(const [value,text] of [['user','个人研究假设'],['company','依据公司资料推演']]){
            const option=element('option',text);option.value=value;control.append(option);
          }
        }else{
          control.type=name==='as_of'?'date':'text';control.maxLength=600;
          if(name==='source')control.placeholder='如年报第 38 页，限公开信息';
          if(name==='reason')control.placeholder='如量价变化、利润率及再投资假设';
        }
        control.value=evidence?.members?'':(evidence?.[name]||'');
        if(name==='basis'&&!control.value)control.value='user';
        control.disabled=busy;control.dataset.veBasis=key+'-'+name;
        controls[key+'-'+name]=inputs[name]=control;
        control.oninput=()=>{
          if(busy||destroyed)return;
          const entry=Object.fromEntries(Object.entries(inputs).map(([k,v])=>[k,v.value.trim()]));
          if(entry.source||entry.as_of||entry.reason){
            draft.evidence={...draft.evidence,[key]:{...entry,value:draft[key]}};
          }else if(draft.evidence){delete draft.evidence[key];}
          note.textContent=entry.source?'仅记录原始出处，未独立核验。':'填写来源才能作为依据。';
          describe();mark();
        };
        wrap.append(control);box.append(wrap);
      }
      note.textContent=evidence?.members?'更换依据会清除原样本。': '先设定取值，再填写依据。修改数值会解除原依据关联。';
      describe();
      return {box,changed(){
        if(active()){
          delete draft.evidence[key];
          for(const [k,v] of Object.entries(inputs))v.value=k==='basis'?'user':'';
          note.textContent='数值已改动，请重新提供依据。';box.open=true;
        }
        describe();
      }};
    }
    function renderAssumptions(){
      const rows=modelRows();let names;
      if(editModel||model)names=modelInputs[editModel||model]||[];
      else if(stock().is_financial||String(stock().sector||'').includes('银行'))names=[...new Set(rows.filter(r=>r.status!=='not_applicable').flatMap(r=>modelInputs[r.model]||[]))];
      else names=[...new Set([...(modelInputs[current?.valuation?.model]||[]),...rows.filter(r=>r.status!=='not_applicable').flatMap(r=>modelInputs[r.model]||[])])];
      fields.replaceChildren();controls={};
      title.textContent='估值假设'+(editModel?' · '+editModel:'');
      intro.textContent='比例按百分比填写，例如 9 表示 9%。修改仅在点击重算后生效。'+(editModel&&editModel!==model?' 当前编辑点估值模型；分布仍使用 '+(model||'自动选择')+'。':'');
      intro.textContent+=' 当前数值是研究假设，不能视为财报预测。新建默认增长为 8%，不从 ROE×留存率自动推导；恢复默认会改变旧假设，已有保存报告保持原版本。';
      for(const key of names){const def=definitions[key];if(!def)continue;const wrap=element('label',def.label+(def.percent?'（%）':def.unit?'（'+def.unit+'）':''));
        const input=element('input');input.type='number';input.step=key==='years'||key==='forward_years'?'1':'any';input.value=toInput(key,draft[key]);input.dataset.veParam=key;
        input.disabled=busy;
        const basis=basisEditor(key),group=element('div',undefined,'ve-parameter');
        input.oninput=()=>{if(busy||destroyed)return;const previous=draft[key];if(input.value.trim()==='')delete draft[key];else {try{draft[key]=fromInput(key,input.value);}catch(_){draft[key]=null;}}if(previous!==draft[key])basis.changed();mark();};
        wrap.append(input);group.append(wrap,basis.box);fields.append(group);controls[key]=input;
      }
      if(!names.length)fields.append(element('p','当前模型尚无可编辑假设，可先核对数据缺口。','ve-muted'));
    }
    function renderModels(){
      modelsBox.replaceChildren();for(const row of modelRows()){const text=row.model+' · '+(row.status==='ok'?'可计算':row.status==='not_applicable'?'不适用':'缺少条件');
        const line=element('div',undefined,'ve-model');line.append(element('strong',text));
        if(row.reason)line.append(element('p',row.reason,'ve-muted'));
        if(row.status==='ok'&&modelInputs[row.model]){const use=element('button','调整 '+row.model+' 假设','btn');use.type='button';use.onclick=()=>{if(busy)return;editModel=row.model;renderAssumptions();fields.scrollIntoView?.({block:'nearest'});};line.append(use);}
        modelsBox.append(line);
      }
    }
    function fieldPeriod(key){
      const data=stock(),p=(data.field_provenance||{})[key]||{};
      if(p.observation_period||p.period)return p.observation_period||p.period;
      if(key==='price'||key==='currency')return data.as_of;
      if(key==='shares')return data.shares_as_of||data.shares_reported_as_of;
      if(key==='dps')return data.dps_period;
      if(key==='roe')return data.roe_period;
      return data.report_date;
    }
    function renderSources(){sourcesBox.replaceChildren();const provenance=stock().field_provenance||{};
      for(const [key,label] of Object.entries(fieldLabels)){const p=provenance[key]||{};if(missing(stock()[key])&&!p.source)continue;
        const row=element('p');row.append(element('strong',label+'：'),element('span',String(p.source||stock().data_source||'来源待核验')+'；期间 '+(fieldPeriod(key)||'待核验')+(p.user_supplied?'；用户补充，未核验':'')));sourcesBox.append(row);}
      if(!sourcesBox.children.length)sourcesBox.append(element('p','尚无来源信息，请先补充原始披露依据。','ve-muted'));
    }
    function rememberField(){
      if(!selectedField||busy)return;
      const values=Object.fromEntries(Object.entries(fieldControls).map(([key,input])=>[key,input.value]));
      fieldDrafts.set(selectedField,{...values,user_supplied:confirm.checked});draftStore?.write(draftScope,selectedField,fieldDrafts.get(selectedField));supplementDirty=true;persistenceStatus();
    }
    function fieldStatus(){
      supplementDirty=fieldDrafts.size>0;error='';
      status.textContent=supplementDirty?`有 ${fieldDrafts.size} 项补充草稿尚未保存：${[...fieldDrafts.keys()].map(k=>fieldLabels[k]||k).join('、')}。保存仅提交当前字段，图表仍使用已应用数据。`:
        dirty?'参数尚未应用，图表仍显示上一次计算。':'当前没有未保存的补充草稿；图表使用已应用数据。';
      notify();
    }
    function selectField(){selectedField=selection.value;const saved=fieldDrafts.get(selectedField);
      fieldControls.value.type=['financial_currency','currency'].includes(selectedField)?'text':'number';
      fieldCaptions.value.textContent=selectedField==='normalized_tax_rate'||selectedField==='roe'?'字段值（%）':'字段值（原始单位）';
      fieldControls.value.value=saved?.value??'';fieldControls.source.value=saved?.source??'';
      fieldControls.period.value=saved?.period??reportDate(fieldPeriod(selectedField));
      fieldControls.currency.value=saved?.currency??(selectedField==='price'?(stock().currency||''):(stock().financial_currency||stock().currency||''));
      fieldControls.currency.parentElement.hidden=['shares','roe','normalized_tax_rate','financial_currency','currency'].includes(selectedField);confirm.checked=saved?.user_supplied??false;
    }
    function renderGaps(){
      const required=current?.data?.calculations?.fcff_estimate?.missing||[];
      const names=Object.keys(fieldLabels).filter(k=>missing(stock()[k])||fieldDrafts.has(k)).sort((a,b)=>Number(required.includes(b))-Number(required.includes(a)));gapSummary.textContent='数据缺口与来源（'+names.filter(k=>missing(stock()[k])).length+'项可补）';
      gapInfo.textContent='查看字段出处和模型缺口；补充会建立新快照，不会改写已有报告或原始数据。'+(required.length?' 当前现金流推导缺少：'+required.map(k=>fieldLabels[k]||k).join('、')+'。请核对同期披露，不得用零、其他年度或期末余额替代未知值。':'');selection.replaceChildren();
      for(const gap of stock().cashflow_input_gaps||[]){if(!missing(stock()[gap.field]))continue;const note=element('p',(fieldLabels[gap.field]||gap.field)+' · '+gap.period+'：'+gap.reason+' ');if(/^https:\/\/www\.sec\.gov\/Archives\//.test(gap.source||'')){const link=element('a','查看该期 SEC 申报');link.href=gap.source;link.target='_blank';link.rel='noopener noreferrer';note.append(link);}gapInfo.append(note);}
      for(const calc of Object.values(stock().calculations||{}))for(const issue of calc.alignment_issues||[])gapInfo.append(element('p','暂停混合口径计算：'+issue,'ve-muted'));
      const audit=stock().cashflow_source_audit;
      if(audit?.status==='unavailable')gapInfo.append(element('p',audit.reason,'ve-muted'));
      else if(audit?.fields&&required.length)gapInfo.append(element('p','原始申报核验已完成；未取得独立金额的项目继续保留缺口。'+(modelRows().some(r=>r.model==='DCF'&&r.status==='ok')?'':'DCF 暂不生成。')+'其他满足条件的模型可继续使用。','ve-muted'));
      for(const key of names){const item=element('option',fieldLabels[key]+(['roe','normalized_tax_rate'].includes(key)?'（%）':'')+(fieldDrafts.has(key)&&!missing(stock()[key])?'（已有值，草稿未应用）':''));item.value=key;selection.append(item);}
      supplement.hidden=!names.length;selection.value=names.includes(selectedField)?selectedField:names[0]||'';selectField();renderModels();renderSources();sourcesBox.hidden=true;modelsBox.hidden=true;
    }
    function update(payload,settings={}){
      if(destroyed)return;
      const same=current&&current.research_pack_id===payload?.research_pack_id&&stock().code===payload?.data?.code;
      if(same&&(dirty||supplementDirty)&&!settings.force)return;
      const previousEdit=stock().code===payload?.data?.code?editModel:'';
      const keepFields=settings.preserveFields&&stock().code===payload?.data?.code
        &&reportDate(stock().report_date)===reportDate(payload?.data?.report_date)
        &&stock().financial_currency===payload?.data?.financial_currency;
      for(const key of settings.savedFields||[]){fieldDrafts.delete(key);draftStore?.remove(draftScope,key);}
      const nextScope=global.IDOSFieldDrafts?.scope({...payload?.data,report_date:reportDate(payload?.data?.report_date)})||null;
      if(!(nextScope?nextScope===draftScope:keepFields)){
        fieldDrafts.clear();for(const [key,values] of draftStore?.load(nextScope)||[])fieldDrafts.set(key,values);
        selectedField=fieldDrafts.keys().next().value||'';
      }
      draftScope=nextScope;
      revision++;current=payload;draft=clone(payload?.valuation?.assumptions||payload?.assumptions||payload?.data?.default_assumptions||{});
      channel=clone(payload?.valuation?.channel||payload?.industry_valuation?.input_channel||{});model=payload?.valuation?.requested_model||(simulations.has(payload?.valuation?.model)?payload.valuation.model:'');dirty=false;supplementDirty=fieldDrafts.size>0;error='';
      if(!modelRows().some(row=>row.model===model&&row.status==='ok'))model='';
      editModel=modelRows().some(row=>row.model===previousEdit&&row.status==='ok')?previousEdit:model;
      modelSelect.replaceChildren();const automatic=element('option','自动选择适用模型');automatic.value='';modelSelect.append(automatic);
      for(const row of modelRows().filter(r=>r.status==='ok'&&simulations.has(r.model))){const option=element('option',row.model);option.value=row.model;modelSelect.append(option);}
      modelSelect.value=model;renderAssumptions();renderGaps();busyState(false);
      apply.disabled=reset.disabled=save.disabled=!current?.research_pack_id;
      status.textContent=current?.research_pack_id?'当前假设已应用；修改后可按同一份数据重算。':'缺少研究快照，请先重新载入公司数据。';
      if(supplementDirty)fieldStatus();persistenceStatus();
    }
    async function calculate(resetDefaults=false,updates=[]){
      if(busy||!current?.research_pack_id||destroyed)return;
      if(supplementDirty&&!resetDefaults&&!updates.length){status.textContent='有尚未保存的补充字段：'+[...fieldDrafts.keys()].map(k=>fieldLabels[k]||k).join('、')+'。请逐项保存或清除对应草稿，再重算。';return;}
      const token=++revision;busyState(true);error='';status.textContent=updates.length?'正在保存新快照并重算…':'正在按当前快照计算…';
      const body={code:stock().code,research_pack_id:current.research_pack_id,assumptions:clone(draft),channel:clone(channel),
        simulation:clone(current.valuation?.simulation||{}),model:model||null,reset_defaults:resetDefaults,field_updates:updates};
      try{
        const response=await fetch('/api/stock/recompute',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
        let value;try{value=await response.json();}catch(_){throw Error(response.ok?'服务返回格式异常，请稍后重试。':`计算请求失败（HTTP ${response.status}），请稍后重试。`);}if(!response.ok)throw Error(value?.detail||value?.error||'计算未完成');
        if(destroyed||token!==revision)return;
        update(value,{force:true,preserveFields:true,savedFields:updates.map(row=>row.field)});status.textContent=updates.length?'已保存新快照并重算；用户补充字段仍标记为待核验。':resetDefaults?'已恢复默认假设并重算。':'已按当前假设重算。';
        if(supplementDirty)fieldStatus();
        options.onResult?.(value);options.onApplied?.(value);
      }catch(exc){if(!destroyed&&token===revision){error=String(exc.message||exc);status.textContent='未应用：'+error;busyState(false);notify();}}
    }
    apply.onclick=()=>calculate();reset.onclick=()=>calculate(true);modelSelect.onchange=()=>{if(busy||destroyed){modelSelect.value=model;return;}model=modelSelect.value;editModel=model;renderAssumptions();mark();};selection.onchange=()=>{if(busy){selection.value=selectedField;return;}selectField();fieldStatus();};
    discard.onclick=()=>{if(busy)return;fieldDrafts.delete(selectedField);draftStore?.remove(draftScope,selectedField);renderGaps();fieldStatus();persistenceStatus();};
    save.onclick=()=>{if(busy)return;if(!missing(stock()[selectedField])){status.textContent='当前快照已有此字段，草稿未应用；可核对来源或清除当前字段草稿，不覆盖已有数值。';return;}if(!confirm.checked){status.textContent='请先确认这是用户提供、未经核验的数据。';return;}
      const raw=fieldControls.value.value.trim();if(!raw){status.textContent='请填写补充字段值；未知不能填零。';return;}
      const value=['financial_currency','currency'].includes(selectedField)?raw.toUpperCase():selectedField==='normalized_tax_rate'?fromInput(selectedField,raw):Number(raw);
      return calculate(false,[{field:selectedField,value,source:fieldControls.source.value.trim(),period:fieldControls.period.value,
        currency:fieldControls.currency.value.trim().toUpperCase(),user_supplied:true}]);};
    sources.onclick=()=>{sourcesBox.hidden=!sourcesBox.hidden;options.onSources?.(current);};models.onclick=()=>{modelsBox.hidden=!modelsBox.hidden;options.onModels?.(current);};
    return {update,isDirty:()=>dirty||supplementDirty,getContext:context,focus({model:requested,section}={}){
      if(destroyed||!current)return;
      if(busy){status.textContent='正在按提交时的假设重算，请等待完成后再调整。';fields.scrollIntoView?.({block:'nearest'});return;}
      if(section==='fields'){gaps.open=true;modelsBox.hidden=false;supplement.scrollIntoView?.({block:'nearest'});selection.focus?.();}
      else {if(requested&&modelRows().some(r=>r.model===requested&&r.status==='ok')&&modelInputs[requested]){editModel=requested;renderAssumptions();}fields.scrollIntoView?.({block:'nearest'});}
    },destroy(){destroyed=true;revision++;current=null;fieldDrafts.clear();host.replaceChildren();}};
  }
  global.IDOSValuationEditor={mount,definitions,modelInputs,fieldLabels,percentKeys,toInput,fromInput,annotateFinancialChanges,reportDate};
})(window);
