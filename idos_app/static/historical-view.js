/* Dated financial reconstruction; no trading statistics without aligned prices. */
(function(){
  const make=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;return n;};
  const number=(v,digits=2)=>typeof v==='number'&&Number.isFinite(v)?v.toLocaleString('zh-CN',{maximumFractionDigits:digits}):'未取得';
  const amount=v=>typeof v==='number'&&Number.isFinite(v)?number(v/1e6):'未取得';
  const labels={pessimistic:'悲观',base:'中性',optimistic:'乐观',stress:'压力',bear:'悲观',bull:'乐观',tail:'压力'};
  const scenarios=(values,units)=>Object.entries(values||{}).map(([key,value])=>`${labels[key]||key}：${units==='millions'?amount(value):number(value)}`).join('；')||'计算条件未齐';
  window.renderDcfHistory=(box,result)=>{
    box.replaceChildren();
    box.append(make('h4',`${result.code||''} · 历史 DCF 情景重建`),make('p',result.note||'按原申报及当时公开的年度数据重建，情景为预先声明的研究假设。'));
    const rows=result.operating_history||[];
    box.append(make('p',`取得 ${rows.length} 个财年；每股值使用对应历史股数。不同财年的股数可能受拆股影响，未统一调整前不能直接比较每股价格。`));
    const wrap=make('div');wrap.className='research-table-wrap';
    const table=make('table');table.className='mini-table';const head=make('tr');
    ['财年截止／披露日','币种','现金流起点（百万）','净债务（百万）','股数（百万）','DCF 每股情景'].forEach(x=>head.append(make('th',x)));table.append(head);
    for(const row of rows){const tr=make('tr');
      [String(row.report_date||row.year)+' / '+String(row.published_at||'未取得'),row.currency||result.currency||'未知',amount(row.fcff??row.fcff_estimate),amount(row.net_debt),amount(row.shares),scenarios(row.dcf_scenarios)].forEach(x=>tr.append(make('td',x)));table.append(tr);
    }
    wrap.append(table);box.append(wrap);
    const assumptions=make('details');assumptions.append(make('summary','展开固定假设与计算底稿'));
    const pre=make('pre',JSON.stringify(result.assumptions||{},null,2));pre.style.whiteSpace='pre-wrap';assumptions.append(pre);
    for(const row of rows){
      const detail=make('details');detail.append(make('summary',String(row.report_date||row.year)+' · 原始来源与企业价值'));
      detail.append(make('p',row.fcff_basis||row.basis||'财报推导，非未来现金流承诺'),make('p','企业价值情景（百万）：'+scenarios(row.enterprise_scenarios,'millions')));
      if(row.missing?.length)detail.append(make('p','缺口：'+row.missing.join('；')));
      if(row.calculations||row.fcff_calculation){const calc=make('pre',JSON.stringify(row.calculations||row.fcff_calculation,null,2));calc.style.whiteSpace='pre-wrap';detail.append(calc);}
      try{const url=new URL(row.source);if(['https:','http:'].includes(url.protocol)){const link=make('a','查看该期原始披露');link.href=url.href;link.target='_blank';link.rel='noopener';detail.append(link);}}catch{}
      assumptions.append(detail);
    }
    box.append(assumptions);
    for(const row of result.skipped_years||[])box.append(make('p',String(row.year??'未知年份')+'：'+(row.missing||[]).join('；')));
    box.append(make('p','交易收益回测状态：'+(result.strategy_blockers||['尚未核验历史交易口径']).join('；')));
    box.append(make('p','情景区间不是历史胜率；本表不输出未经验证的策略收益。'));
  };

  window.renderHkDcfHistory=(box,result)=>{
    box.replaceChildren();
    const rows=result.operating_history||[],coverage=result.coverage||{};
    const paragraph=text=>box.append(make('p',text));
    const link=(parent,label,value)=>{try{const url=new URL(value);if(url.protocol!=='https:')return;
      const a=make('a',label);a.href=url.href;a.target='_blank';a.rel='noopener noreferrer';parent.append(a,make('span',' · '));}catch{}};
    const table=(parent,headers,data)=>{
      const wrap=make('div');wrap.className='research-table-wrap';wrap.setAttribute('tabindex','0');
      const node=make('table');node.className='mini-table';const head=make('thead'),tr=make('tr');
      headers.forEach(x=>tr.append(make('th',x)));head.append(tr);node.append(head);
      const body=make('tbody');data.forEach(values=>{const tr=make('tr');values.forEach(x=>tr.append(make('td',x)));body.append(tr);});node.append(body);wrap.append(node);parent.append(wrap);
    };
    box.append(make('h4',`${result.code||''} · 港股历史 DCF 数据核验与条件性重建`));
    paragraph(result.note||'只使用原始年度披露，缺失数据不回填。');
    paragraph(`已核验底稿 ${rows.length} 年 · 条件性企业价值 ${coverage.enterprise_values??0} 年 · 港币企业价值 ${coverage.hkd_enterprise_values??0} 年 · 每股 DCF ${coverage.per_share_values??0} 年`);
    if(rows.length){
      table(box,['财年截止／披露日（香港）','经营现金流（百万元 CNY）','现金资本支出（百万元 CNY）','报表推导起点（百万元 CNY）','计算状态'],rows.map(r=>[
        `${r.report_date||r.year||'财年未取得'} / ${r.published_at||'披露日未取得'}${r.published_time_hk?' '+r.published_time_hk:''}`,
        amount(r.inputs?.ocf),amount(r.capex),amount(r.fcff),r.status==='conditional_enterprise'?'可做条件性企业价值实验；每股值待补':'FCFF口径未齐；未生成估值']));
      const available=rows.filter(r=>r.status==='conditional_enterprise');
      if(available.length){
        if(available.some(r=>Number.isFinite(r.original_enterprise_scenarios?.['中性']))){
          box.append(make('h4','按各年公开财报重建的企业价值（百万 CNY，非每股价格）'));
          table(box,['财年','悲观','中性','乐观','压力'],available.map(r=>[
            r.report_date||r.year,...['悲观','中性','乐观','压力'].map(k=>amount(r.original_enterprise_scenarios?.[k]))]));
        }
        box.append(make('h4','条件性企业价值（百万 HKD，非每股价格）'));
        table(box,['财年','悲观','中性','乐观','压力','披露前历史参考汇率'],available.map(r=>{
          const fx=r.fx||{};return [r.report_date||r.year,...['悲观','中性','乐观','压力'].map(k=>amount(r.enterprise_scenarios?.[k])),
            fx.status==='available'&&Number.isFinite(fx.rate)?`1 CNY = ${fx.rate.toFixed(6)} HKD（${fx.date}）`:'未取得可靠历史汇率，港币值暂停'];}));
        paragraph('固定研究参数：预测5年、永续增长2%；悲观增长2%／WACC 12%，中性5%／10%，乐观8%／9%，压力−5%／14%。不是当年市场预期，也不是概率分布。');
      }
    }else paragraph('尚未取得可核验的原始年度DCF底稿，未生成估值。');
    const capitalRows=rows.filter(r=>r.capital_audit);
    if(capitalRows.length){
      box.append(make('h4','历史股数核验（股，未摊薄）'));
      table(box,['财年','期末已发行','回购待注销','奖励计划持股','期末未摊薄基数','状态'],capitalRows.map(r=>{
        const a=r.capital_audit,fields=Object.fromEntries((a.rows||[]).map(x=>[x.key,x.value]));
        return [r.report_date||r.year,number(fields.issued,0),number(fields.treasury,0),number(fields.award_held,0),number(a.basic_period_end_shares,0),a.share_status==='reconciled_basic'?'股数变动已勾稽；每股估值仍待权益桥接':'股数核验未通过'];
      }));
      paragraph('已注销股份不再重复扣减；奖励计划持股与回购库存股分开。此处为财年末未摊薄基数，不是披露日股数或EPS加权平均股数，尚未作为DCF分母。');
      const periodNote=capitalRows.find(r=>r.capital_audit.period_note)?.capital_audit.period_note;
      if(periodNote)paragraph(periodNote);
      const eventRows=capitalRows.filter(r=>r.capital_audit.prepublication);
      if(eventRows.length){
        box.append(make('h4','年报公开前股本观察（股）'));
        table(box,['对应财年／公告观察日','已发行总数','公告A栏库存股','公告B栏待注销','扣除两项后（未扣奖励持股）','状态'],eventRows.map(r=>{
          const e=r.capital_audit.prepublication;
          return [`${r.year} / ${e.observed_at||'未取得'}`,number(e.issued_total,0),number(e.treasury,0),number(e.pending_cancellation,0),number(e.issued_after_repurchase,0),
            e.status==='snapshot_reconciled'?'公告核验通过；不是稀释股数':'公告未通过核验'];
        }));
        paragraph('只采用年报公开日前已披露的公告；以上观察日不等于财年末或年报公开日。库存股为零不代表待注销回购为零；缺失的奖励计划持股未使用年末数字补齐。此观察单独展示，不作为年末DCF的额外前置条件。');
      }
      const dilutionRows=capitalRows.filter(r=>r.capital_audit.dilution_status);
      if(dilutionRows.length){
        box.append(make('h4','潜在稀释核验（原始年度披露）'));
        table(box,['财年','未行权期权（份）','其中可行权（份）','已授出未转交奖励（股）','其中已归属未转交（股）','状态'],dilutionRows.map(r=>{
          const a=r.capital_audit,f=Object.fromEntries((a.rows||[]).map(x=>[x.key,x.value]));
          return [r.report_date||r.year,...['options_outstanding','options_exercisable','awards_outstanding','awards_vested_pending'].map(k=>number(f[k],0)),
            a.dilution_status==='movements_reconciled'?'数量勾稽通过；尚非稀释分母':'缺项或不一致，暂停采用'];
        }));
        paragraph('核验方法：期权行权数扣除用于支付行权款及个税而放弃收取的股份，再与净发行股数核对。奖励股份义务和计划持股分开列示；没有直接相加生成稀释后股数。');
        const termRows=dilutionRows.filter(r=>r.capital_audit.option_terms);
        if(termRows.length){
          box.append(make('h4','期权合同期限与年末价值核查'));
          table(box,['财年','原文核对行数','年末存续明细行数','加权合同剩余年限','年末权利价值'],termRows.map(r=>{
            const t=r.capital_audit.option_terms,ok=t.status==='terms_reconciled';
            return [r.report_date||r.year,ok?number(t.reviewed_rows,0):'核验未通过',ok?number(t.outstanding_rows,0):'未取得',
              ok&&Number.isFinite(t.weighted_remaining_years)?number(t.weighted_remaining_years,3)+' 年':'未取得','未取得；未计入每股DCF'];
          }));
          paragraph('期限由各批次原文到期日与财年末日期计算，不是授予时的7年，也不是预计行权时间。合同条款核验通过不等于年末定价完成；详细批次及来源可在逐年底稿中展开。');
        }
        box.append(make('h4','权益投资明细（百万元 CNY，未计入每股估值）'));
        table(box,['财年','上市联营权益公允价值','非流动FVPL上市投资','非流动FVOCI上市投资','状态'],dilutionRows.map(r=>{
          const a=r.capital_audit,f=Object.fromEntries((a.rows||[]).map(x=>[x.key,x.value]));
          return [r.report_date||r.year,...['listed_associates_fv','fvtpl_listed','fvoci_listed'].map(k=>amount(f[k])),
            a.investment_status==='categories_reconciled'?'分类勾稽通过；税后归属待核验':'缺项或不一致，暂停采用'];
        }));
        paragraph('上市联营公允价值包含直接及间接持有权益；FVPL、FVOCI明细属于原有金融资产总额。以上不是新增资产，不能与原账面总额重复加回。各项尚未完成税后归母调整。');
      }
    }
    for(const row of rows){
      const item=make('details');item.append(make('summary',`${row.report_date||row.year||'财年未取得'} · 已核验数据、来源与剩余缺口`));
      item.append(make('p',row.basis),make('p',row.model_role));
      const list=make('ul');for(const reason of row.missing||[])list.append(make('li',reason));item.append(list);
      table(item,['原文项目','金额（百万元 CNY）','原始文件 PDF 页'],Object.values(row.field_provenance||{}).filter(p=>p.original_unit).map(p=>[p.label,amount(p.value),String(p.page)]));
      const refs=make('p');for(const page of [...new Set(Object.values(row.field_provenance||{}).map(p=>p.page).filter(Number.isInteger))])link(refs,`原文第 ${page} 页`,`${row.source}#page=${page}`);item.append(refs);
      item.append(make('p',`期末已发行股数：${number(row.issued_shares)} 股，仅作资料展示，尚未作为DCF分母。`));
      if(row.capital_audit){
        const a=row.capital_audit,capital=make('details');capital.append(make('summary','展开股数勾稽与权益桥接底稿'));
        capital.append(make('p',a.share_formula||'股数底稿不可用'),make('p',a.share_note));
        if(a.dilution_note)capital.append(make('p',a.dilution_note));
        if(a.rights_value_review){
          const v=a.rights_value_review;
          capital.append(make('h4','年末权利价值核查'));
          table(capital,['项目','原始披露','每股DCF处理'],[
            ['当年新授期权的授予日加权价值',number(v.option_grant_date_fv_hkd,2)+' HKD／股','不是年末存续期权价值，未用于扣减'],
            ['当年新授奖励的授予日加权价值',number(v.award_grant_date_fv_hkd,2)+' HKD／股','不是年末存续奖励价值，未用于扣减'],
            ['长期现金结算激励负债',amount(v.cash_settled_long_term_cny)+' 百万元 CNY','期末计量、已取得服务部分；与费用及结算现金流尚待核对'],
            ['现金结算激励流动部分','未单列','保留未知，不按零计算']]);
          if(v.note)capital.append(make('p',v.note));
          const policy=make('p');link(policy,'现金结算激励年末计量政策',v.cash_settled_policy_source);capital.append(policy);
        }
        if(a.option_terms){
          const t=a.option_terms,terms=make('details');terms.append(make('summary','展开期权合同批次、到期日与来源'));
          if(t.status==='terms_reconciled'){
            terms.append(make('p',t.note),make('p',t.vesting_note),make('p',t.remaining));
            table(terms,['授予日','行权期首日','到期日','期末份数','行权价（HKD／股）','归属条款','PDF页'],
              (t.rows||[]).filter(r=>r.outstanding>0).map(r=>[r.grant_date,r.exercise_start,r.expiry_date,number(r.outstanding,0),
                number(r.strike_hkd,2),r.vesting_terms,String(r.page)]));
            const refs=make('p'),seen=new Set();for(const r of t.rows||[]){
              for(const [label,source] of [[`批次原文第 ${r.page} 页`,r.source],['归属条款原文',r.vesting_source]]){
                if(source&&!seen.has(source)){seen.add(source);link(refs,label,source);}
              }
            }terms.append(refs);
          }else terms.append(make('p',t.reason||'批次核验未通过；未推导剩余期限。'));
          capital.append(terms);
        }
        if(a.year_end_pricing_inputs){
          const p=a.year_end_pricing_inputs;
          capital.append(make('h4','年末期权定价依据'));
          table(capital,['项目','已核验数据','用途边界'],[
            ['普通股收盘价',p.stock_close?`${p.stock_close.period} · ${number(p.stock_close.value,2)} HKD／股`:'未取得原始行情核验','普通股价格，不是期权价值'],
            ['期限匹配零息利率','尚未形成','下表为原始收益率，不直接套入期权定价'],
            ['预期波动率、未来股息、提前行权','尚缺可靠估计依据','不沿用授予日参数，不把缺失值当作零']]);
          if(p.stock_price_reference){
            const r=p.stock_price_reference;
            table(capital,['补充价格依据','已核验数据','原始口径'],[
              ['机构年末参考价格',`${r.period} · ${number(r.value,2)} HKD／股`,r.basis],
              ['交叉核验',`${r.cross_check.document_date} 晨报 · ${number(r.cross_check.value,2)} HKD／股`,r.cross_check.note]]);
            capital.append(make('p',r.note));
          }
          if(p.reason)capital.append(make('p',p.reason));
          if(p.rate_observations?.length)table(capital,['观察日期','期限','收益率（%／年）','原始口径'],p.rate_observations.map(r=>[
            r.period,r.tenor,Number.isFinite(r.value)?number(r.value,3):'原表未披露',r.basis]));
          capital.append(make('p',p.note),make('p',p.timing_note));
          const gaps=make('ul');for(const gap of p.remaining||[])gaps.append(make('li',gap));capital.append(gaps);
          const refs=make('p'),seen=new Set();
          if(p.stock_close)link(refs,'港交所当日收盘价原文',p.stock_close.source);
          if(p.stock_price_reference){
            link(refs,'普信年末持仓原文（第6页）',p.stock_price_reference.source+'#page=6');
            link(refs,'交银国际晨报核对（第3页）',p.stock_price_reference.cross_check.source+'#page=3');
          }
          for(const r of p.rate_observations||[])if(!seen.has(r.source)){
            seen.add(r.source);link(refs,r.basis+'（官方历史表）',r.source);
          }capital.append(refs);
        }
        if(a.grant_pricing_review){
          const g=a.grant_pricing_review,range=v=>Array.isArray(v)&&v.length===2&&v.every(Number.isFinite)?
            (v[0]===v[1]?number(v[0],2):`${number(v[0],2)}–${number(v[1],2)}`)+'%':'未取得';
          const grant=make('details');grant.append(make('summary','授予日期权参数核验（不能替代年末参数）'));
          if(g.status==='grant_date_only')table(grant,['原文参数','授予日口径','年末用途'],[
            ['普通股加权平均价格',number(g.stock_price_hkd,2)+' HKD／股','不是年末股票价格'],
            ['无风险利率',range(g.risk_free_percent),'不是年末期限匹配零息利率'],
            ['股息率',range(g.dividend_yield_percent),'不是年末未来股息假设'],
            ['预期波动率',range(g.expected_volatility_percent),'未取范围中点或直接延用']]);
          else grant.append(make('p','授予日期权参数未通过核验，未采用缺项或异常数值。'));
          grant.append(make('p',g.note));const refs=make('p');link(refs,'附注35授予日估值参数原文',g.source);grant.append(refs);capital.append(grant);
        }
        if(a.option_moneyness_review){
          const m=a.option_moneyness_review,detail=make('details');detail.append(make('summary','年末期权价内金额核对（不是估值或价值下限）'));
          detail.append(make('p',m.note));
          if(m.status==='arithmetic_only'){
            table(detail,['核对项','金额或数量'],[
              ['年末普通股价格',`${m.period} · ${number(m.underlying_price,2)} HKD／股`],['价格依据',m.price_basis],
              ['覆盖未行权期权',number(m.covered_options,0)+' 份'],['其中价内期权',number(m.in_the_money_options,0)+' 份'],
              ['逐批价内金额合计',amount(m.intrinsic_amount_hkd)+' 百万元 HKD'],['年末期权公允价值','仍未取得，未用于每股DCF']]);
            detail.append(make('p',m.formula));const refs=make('p');link(refs,'普通股价格原文',m.price_source);detail.append(refs);
          }else detail.append(make('p',m.reason||'未通过核验，未计算价内金额'));
          capital.append(detail);
        }
        if(a.investment_bridge_review){
          const i=a.investment_bridge_review;
          capital.append(make('h4','投资计量与税后归属核对（百万元 CNY）'));
          table(capital,['项目','金额','用途边界'],[
            ['上市联营投资账面金额',amount(i.listed_book),'不是投资税基'],
            ['同组上市联营权益公允价值',amount(i.listed_fair_value),'包括直接及间接权益'],
            ['公允价值减账面差额',amount(i.listed_fair_value_minus_book),'计量替换差额，不是新增资产'],
            ['非上市联营投资账面金额',amount(i.unlisted_book),'未以账面金额代替公允价值'],
            ['投资处置税款',amount(i.investment_disposal_tax),'税基及处置路径未齐'],
            ['税后归属腾讯股东的投资价值',amount(i.after_tax_parent_value),'归属链及少数权益调整未齐']]);
          if(i.status!=='pretax_basis_reconciled')capital.append(make('p','联营投资分类缺项或不一致，未采用汇总和差额。'));
          capital.append(make('p',i.note));const refs=make('p');link(refs,'联营投资账面分类',i.book_source);link(refs,'上市联营权益公允价值',i.fair_value_source);link(refs,'账面递延税分类',i.tax_source);capital.append(refs);
        }
        if(a.investment_lookthrough_review){
          const review=a.investment_lookthrough_review,detail=make('details');
          detail.append(make('summary','逐项投资归属核查（UMG，尚不能用于估值）'),make('p',review.note));
          if(review.status!=='partial_evidence')detail.append(make('p',review.reason||'原始投资资料暂不可核验，未采用其他年度资料。'));
          for(const r of review.status==='partial_evidence'?(review.rows||[]):[]){
            detail.append(make('h4',`${r.entity} · ${r.period}`),make('p',`资料公开：${r.published_at}；本次历史截止日：${r.knowledge_cutoff}；登记申报日：${r.notification_date}`));
            const percent=v=>Number.isFinite(v)?number(v,2)+'%':'未取得';
            table(detail,['原始披露项目','已核验内容'],[
              ['申报主体',r.notifying_holder],['持有路径（原文列示）',(r.holding_entities||[]).join(' / ')],
              ['登记资本权益',percent(r.registered_capital_percent)],['登记投票权（含协议汇总）',percent(r.registered_voting_percent)],
              ['腾讯股东最终经济权益','未核验'],['逐项投资税基与处置税款','未核验'],['各层少数权益价值','未核验']]);
            if(r.structure_event)detail.append(make('p',`${r.structure_event.date}：${r.structure_event.note}`));
            for(const text of [r.ownership_gap,r.tax_gap,r.nci_gap])detail.append(make('p',text));
            if(r.year_end_statement_review){
              const h=r.year_end_statement_review;detail.append(make('h4','年末持股说明（公司治理披露，约数）'));
              if(h.status==='approximate_year_end_statement'){
                table(detail,['核查项目','原文口径与核验状态'],[
                  ['说明对应日期',h.period],
                  ['腾讯经两家子公司间接持有UMG',Number.isFinite(h.approximate_group_percent)?'约 '+percent(h.approximate_group_percent):'未取得'],
                  ['两条路径的年末实际股数','未核验；不沿用5月申报数量'],
                  ['最终归母份额／逐项税基／少数权益价值','未核验；未用于每股DCF']]);
                const ref=make('p');link(ref,'年报年末持股说明',h.source);link(ref,'投资税项汇总口径',h.tax_scope_source);detail.append(ref,make('p',h.note));
              }else detail.append(make('p',h.reason||'年末持股说明未通过核验。'));
            }
            if(r.registration_review){
              const h=r.registration_review;detail.append(make('h4','监管申报股数拆分（申报时点，非年末持股）'));
              if(h.status==='archived_notification_only'){
                detail.append(make('p',`申报时点：${h.notification_date}；已公开的存档日期：${h.archived_at}。本地留存为已人工核验的历史页面文本。`));
                const count=v=>Number.isSafeInteger(v)&&v>=0?number(v,0):'未取得';
                table(detail,['持有路径／权利','UMG普通股（股）','投票权（票）'],[
                  ...(h.rows||[]).map(x=>[x.holder,count(x.shares),count(x.votes)]),
                  ['申报合计（不是最终归母数量）',count(h.registered_shares),count(h.registered_votes)]]);
                const ref=make('p');link(ref,'AFM原始历史存档',h.source);detail.append(ref);
              }else detail.append(make('p',h.reason||'监管历史股数未通过核验，未采用当前登记回填。'));
              detail.append(make('p',h.note));
            }
            if(r.reverse_holding_review){
              const h=r.reverse_holding_review;detail.append(make('h4','反向持股：UMG持有腾讯音乐（原币 EUR）'));
              if(h.status==='original_year_disclosure'){
                const eur=v=>Number.isFinite(v)?number(v/1e6,2)+' 百万 EUR':'未取得';
                table(detail,['原始披露项目','同一年度原文数据','用途边界'],[
                  ['UMG持有腾讯音乐的比例',percent(h.interest_percent),'不是腾讯持有UMG的比例'],
                  ['UMG账面列示的该投资金额',eur(h.carrying_value_eur),'属于UMG资产，不直接加到腾讯股东价值'],
                  ['累计未实现收益',eur(h.unrealized_gain_eur),'不是投资税基，不据此倒算税基'],
                  ['平均购买价','不适用（原文 na）','未当作零购买成本或零税基'],
                  ['最终归母份额／少数权益净调整','未核验','未计入每股DCF']]);
                const ref=make('p');link(ref,'原始年度上市投资组合',h.source);detail.append(ref);
              }else detail.append(make('p',h.reason||'反向持股底稿未通过核验，未用其他年度数据替代。'));
              detail.append(make('p',h.note));
            }
            const refs=make('p');link(refs,'原始年度股东信息',r.source);link(refs,'官方年报发布日期',r.publication_source);detail.append(refs);
          }
          capital.append(detail);
        }
        if(a.subsidiary_layer_review){
          const r=a.subsidiary_layer_review,detail=make('details');
          detail.append(make('summary','腾讯音乐权益分层核验（账面金额，非少数权益估值）'),make('p',r.note));
          if(r.status!=='partial_evidence')detail.append(make('p',r.reason||'原始资料暂不可核验，未使用其他年度数据。'));
          else{
            detail.append(make('h4',`${r.entity} · ${r.period} · 未经审计业绩公告`),
              make('p',`资料公开：${r.published_at}；本次历史截止日：${r.knowledge_cutoff}。金额单位：百万元 CNY；仅使用原公告当年人民币栏。`));
            const eq=k=>r.equity_status==='book_reconciled'?amount(r[k]):'未取得';
            table(detail,['权益层次／项目','账面金额','口径'],[
              ['腾讯音乐全体股东应占权益',eq('holder_equity'),'尚未分配至腾讯控股股东'],
              ['腾讯音乐下属公司的非控股权益',eq('nested_nci'),'不等于腾讯音乐自身外部股东权益'],
              ['腾讯音乐集团权益合计',eq('total_equity'),'上两项合计，不是市场价值'],
              ['腾讯音乐集团递延税负债',r.tax_status==='book_only'?amount(r.deferred_tax_liability):'未取得','集团账面余额，非逐项投资税款'],
              ['逐项投资税基／最终归母份额／各层少数权益价值','未核验','未用于历史每股DCF']]);
            if(r.equity_status!=='book_reconciled')detail.append(make('p',r.equity_reason||'权益分层未通过核验。'));
            detail.append(make('p',r.tax_note));
            const refs=make('p');link(refs,'原始公告权益及税负',r.source);link(refs,'公告发布日期',r.publication_source);detail.append(refs);
            if(r.distribution?.status==='event_only'){
              const e=r.distribution;detail.append(make('h4','UMG股份分派事件（不能外推年末持股）'));
              table(detail,['事件月份','收到的UMG权益','视同处置收益（公告精度）'],[[e.month,number(e.received_percent,2)+'%',number(e.reported_gain_billion_cny*10,1)+' 亿元 CNY']]);
              detail.append(make('p',e.note));const eventRef=make('p');link(eventRef,'腾讯音乐分派事件原文',e.source);detail.append(eventRef);
            }else if(r.distribution_reason)detail.append(make('p',r.distribution_reason));
          }
          capital.append(detail);
        }
        if(a.ownership_review){
          const o=a.ownership_review;
          capital.append(make('h4','主要子公司权益比例核对（非少数权益估值）'));
          table(capital,['子公司','集团持有权益','集团外比例（算术补数）','披露口径'],(o.rows||[]).map(r=>[
            r.entity,Number.isFinite(r.group_equity_percent)?number(r.group_equity_percent,2)+'%':'未取得',
            Number.isFinite(r.outside_reported_percent)?number(r.outside_reported_percent,2)+'%':'未取得',r.basis]));
          capital.append(make('p',o.note));const refs=make('p'),seen=new Set();
          for(const r of o.rows||[])if(r.source&&!seen.has(r.source)){seen.add(r.source);link(refs,'附注48原始持股比例',r.source);}
          link(refs,'非全资子公司披露范围',o.limitations_source);capital.append(refs);
        }
        if(a.debt_basis_review){
          const d=a.debt_basis_review;
          capital.append(make('h4','票据计量口径调整（百万元 CNY）'));
          table(capital,['票据账面金额','披露公允价值','公允价值减账面差额'],[
            [amount(d.notes_book),amount(d.notes_fair_value),amount(d.notes_fair_value_minus_book)]]);
          capital.append(make('p',d.borrowings_basis),make('p',d.note));
          const refs=make('p');link(refs,'借款计量原文',d.borrowings_source);link(refs,'票据公允价值原文',d.notes_source);capital.append(refs);
        }
        if(a.other_financial_assets_review){
          const d=a.other_financial_assets_review;
          capital.append(make('h4','其他金融资产与对冲核验（百万元 CNY）'),
            make('p',d.status==='categories_reconciled'?'计量分类、流动性分类均勾稽通过；对冲净调整仍未确定。':'分类缺项或不一致，暂停采用汇总。'));
          table(capital,['项目','年报金额','用途边界'],[
            ['资金投资（摊余成本）',amount(d.treasury),'与下项组成资产合计'],
            ['衍生工具及其他（公允价值）',amount(d.derivatives),'混合项，不等于利率互换价值'],
            ['其他金融资产合计',amount(d.total),'不与明细重复相加'],
            ['其中：非流动',amount(d.noncurrent),'流动性分类'],
            ['其中：流动',amount(d.current),'流动性分类'],
            ['利率互换名义本金',amount(d.interest_swap_notional),'合同规模，不能加减权益'],
            ['估值可用对冲净调整',amount(d.net_hedge_adjustment),'未直接改变净债务或每股DCF']]);
          capital.append(make('p',d.note));const refs=make('p');link(refs,'其他金融资产附注28原文',d.source);capital.append(refs);
        }
        if(a.interest_swap_review){
          const h=a.interest_swap_review;
          capital.append(make('h4','利率互换已披露金额（百万元 CNY）'));
          capital.append(make('p',h.status==='disclosed_components'?'附注4.1明细已与附注28名义本金及资产分类核对。':'互换数据缺项或跨附注核对未通过，暂停采用汇总。'));
          table(capital,['已披露项目','金额','范围及用途'],[
            ['流动互换资产',amount(h.current_asset),'附注4.1当年栏'],
            ['非流动互换资产',amount(h.noncurrent_asset),'原文零余额与未披露分开处理'],
            ['互换资产合计',amount(h.asset_fair_value),'已包含在其他金融资产中，不重复加回'],
            ['非流动互换负债',amount(h.noncurrent_liability),'金额正列；未披露不推定为零'],
            ['上述资产减已披露非流动负债',amount(h.disclosed_asset_less_noncurrent_liability),'仅为已披露项目差额，不是完整权益调整'],
            ['混合资产扣除互换资产后余项',amount(h.other_mixed_asset_remainder),'余项未进一步分类，不全当作对冲价值']]);
          capital.append(make('p',h.liability_note),make('p',h.note));const refs=make('p');link(refs,'附注4.1互换资产负债原文',h.source);capital.append(refs);
        }
        if(a.annual_eps_status||a.tax_status){
          table(capital,['补充核验','状态','用途边界'],[
            ['年度稀释EPS',a.annual_eps_status==='reconciled_period_measure'?'股数及利润调整勾稽通过':'缺项或不一致',
              '年度加权平均股数不是年末稀释股数；年度利润扣减不是期末权利价值'],
            ['递延税负债',a.tax_status==='reconciled_book_tax'?'分类与抵销勾稽通过':'缺项或不一致',
              '账面税负不是投资出售税款；分类、总额和净额不重复扣除'],
            ['流动应付款分类',a.current_claims_status==='categories_reconciled'?'明细合计核对通过':'缺项或不一致',
              '收购对价、应付利息与资本开支款项需与营运资金及债项对齐，不自动全部扣除']]);
          if(a.annual_eps_note)capital.append(make('p',a.annual_eps_note));
          if(a.tax_note)capital.append(make('p',a.tax_note));
        }
        if(a.prepublication){
          const e=a.prepublication,events=make('details');events.append(make('summary','展开披露前股本公告与待注销明细'));
          if(e.status==='snapshot_reconciled'){
            events.append(make('p',`公告观察日 ${e.observed_at}，公告发布日 ${e.published_at}；年报公开日 ${e.cutoff}。${e.publication_basis}`));
            table(events,['公告内部核验','股数'],[
              [`上份申报结存（${e.opening_date}）`,number(e.opening_issued,0)],['本次期权行权净发行',number(e.option_net_issued,0)],
              ['本次申报已发行总数',number(e.issued_total,0)],['相对财年末已发行总数的净变化',number(e.change_from_year_end,0)]]);
            events.append(make('p',e.change_note));
            table(events,['回购日期（尚未注销）','股数'],(e.pending_rows||[]).map(p=>[p.date,number(p.shares,0)]));
            events.append(make('p',e.note),make('p',e.remaining));
            const source=make('p');link(source,'原始股本公告第1页',e.source+'#page=1');link(source,'待注销明细第2页',e.source+'#page=2');link(source,'待注销仍计入已发行总数的说明',e.policy_source);events.append(source);
            events.append(make('p','股本公告 SHA-256：'+e.content_hash));
          }else events.append(make('p',e.reason||'未取得可靠公告，未生成股数调整。'));
          capital.append(events);
        }
        table(capital,['核验项','结果'],(a.checks||[]).map(c=>[c.label,c.status==='matched'?'勾稽一致':c.status==='conflict'?'不一致，暂停使用':'缺项，暂停使用']));
        capital.append(make('p',a.subtotal_note));
        table(capital,['账面核对小计（不是完整估值净债务）','百万元 CNY'],[
          ['借款＋票据＋租赁',amount(a.debt_book_subtotal)],['上述小计－现金及现金等价物',amount(a.cash_net_book_subtotal)],
          ['定期存款（单列，未自动加回）',amount(a.term_deposits_book)]]);
        const capitalValue=f=>f.unit==='股'||f.unit==='份'?number(f.value,0)+' '+f.unit:
          f.unit==='HKD／股'?number(f.value,2)+' HKD／股':f.unit==='CNY'?amount(f.value)+' 百万元 CNY':f.unit==='%'?number(f.value,2)+'%':'单位未核验';
        table(capital,['原文项目','金额或数量','口径及用途'],(a.rows||[]).map(f=>[f.label,capitalValue(f),f.note]));
        const refs=make('p');link(refs,'基本EPS排除项目口径',a.share_policy_source);link(refs,'少数权益披露及现金使用限制',a.limitations_source);
        link(refs,'子公司激励结算政策',a.subsidiary_awards_source);
        const seen=new Set();for(const f of a.rows||[])if(!seen.has(f.source)){seen.add(f.source);link(refs,`资本原文第 ${f.page} 页`,f.source);}capital.append(refs);
        capital.append(make('p','完整普通股价值与估值分母：未完成。账面小计和已核验股数不会自动变成每股估值。'));item.append(capital);
      }
      const sources=make('p');link(sources,'期末股数',row.shares_source);link(sources,'发布日期证据',row.publication_source);link(sources,'历史汇率来源',row.fx?.source);item.append(sources);
      const fx=row.fx||{};item.append(make('p',fx.status==='available'?`${fx.provider} · ${fx.date} · ${fx.formula}。${fx.note}`:fx.reason||'未取得可靠历史汇率'));
      if(row.status==='conditional_enterprise')item.append(make('p','换汇前企业价值（百万 CNY）：'+scenarios(row.original_enterprise_scenarios,'millions')));
      if(row.fcff_calculation){
        const calc=row.fcff_calculation;item.append(make('p','计算：'+calc.formula));
        table(item,['计算输入','数值（金额为百万元 CNY；税率为%）'],Object.entries(calc.inputs||{}).map(([k,v])=>[calc.input_labels?.[k]||k,k==='historical_tax_rate'?(Number.isFinite(v)?number(v*100,4)+'%':'未取得'):amount(v)]));
        item.append(make('p',calc.verification));
      }
      item.append(make('p','原始文件 SHA-256：'+(row.content_hash||'未取得')));box.append(item);
    }
    if(result.skipped_years?.length){const gaps=make('details');gaps.append(make('summary',`未覆盖年份（${result.skipped_years.length} 年）`));result.skipped_years.forEach(r=>gaps.append(make('p',`${r.year}：${(r.missing||[]).join('；')}`)));box.append(gaps);}
    paragraph('交易收益回测仍未开放：'+(result.strategy_blockers||[]).join('；'));
  };

  window.renderHkHistory=(box,result)=>{
    box.replaceChildren();
    const rows=result.operating_history||[],coverage=result.coverage||{};
    const paragraph=text=>box.append(make('p',text));
    const link=(parent,label,value)=>{
      try{const url=new URL(value);if(url.protocol!=='https:')return;
        const a=make('a',label);a.href=url.href;a.target='_blank';a.rel='noopener noreferrer';parent.append(a,make('span',' · '));
      }catch{}
    };
    const table=(title,headers,data)=>{
      box.append(make('h4',title));const wrap=make('div');wrap.className='research-table-wrap';wrap.setAttribute('tabindex','0');
      const node=make('table');node.className='mini-table';const head=make('thead'),tr=make('tr');headers.forEach(x=>tr.append(make('th',x)));head.append(tr);node.append(head);
      const body=make('tbody');data.forEach(values=>{const tr=make('tr');values.forEach(x=>tr.append(make('td',x)));body.append(tr);});node.append(body);wrap.append(node);box.append(wrap);
    };
    box.append(make('h4',`${result.code||''} · 港股历史披露与 DDM 重建`));paragraph(result.note||'按原始年度披露核验，缺失数据不回填。');
    paragraph(`请求 ${coverage.requested_years??'—'} 年 · 已核验财报 ${rows.length} 年 · 期末已发行股数 ${coverage.issued_share_rows??0} 年 · 历史汇率 ${coverage.historical_fx_rows??0} 年 · 港币估值 ${coverage.per_share_values??0} 年`);
    if(!rows.length)paragraph('本次尚未取得可核验的年度原始文件，未生成估值。具体缺口见下方。');
    else{
      table('原始年度数据（财报保留原币）',['财年截止／年度文件发布日（香港）','收入（亿元，原币）','归母利润（亿元，原币）','期末已发行股数（股）','DDM股息（每普通股，原币）'],rows.map(r=>[
        `${r.report_date||r.year||'财年未取得'} / ${r.published_at||'披露日未取得'}${r.published_time_hk?' '+r.published_time_hk:''}`,
        `${number(typeof r.revenue==='number'?r.revenue/1e8:null)} ${r.financial_currency||r.currency||'未知'}`,`${number(typeof r.net_income==='number'?r.net_income/1e8:null)} ${r.financial_currency||r.currency||'未知'}`,
        number(r.issued_shares),`${number(r.dps,6)} ${r.dividend_currency||'未知'} · ${r.dividend_kind||'拟派末期现金股息'}`]));
      table('条件性 DDM 情景（HKD／股）',['财年','悲观','中性','乐观','压力','股息原币→港币历史参考汇率'],rows.map(r=>{
        const fx=r.dividend_fx||r.fx||{};return [r.report_date||r.year,...['悲观','中性','乐观','压力'].map(k=>number(r.ddm_scenarios?.[k])),
          fx.status==='available'&&Number.isFinite(fx.rate)?`1 ${fx.from_currency||r.dividend_currency||'CNY'} = ${fx.rate.toFixed(6)} HKD（${fx.date}）`:fx.status==='identity'?'原币为HKD，不换汇':'未取得可靠历史汇率'];
      }));
      const verifiedShares=rows.filter(r=>Number.isFinite(r.issued_shares)&&r.issued_shares>0).length;
      paragraph(`已展示的 ${rows.length} 个财年中，${verifiedShares} 年已核验期末已发行股数；每股 DCF 是否可用，以历史 DCF 的逐年底稿为准。DDM 使用原文每股股息，不依赖总股数。`+(result.code==='00700'?'腾讯股息原本为港币，不重复换汇。':'非港币股息缺少可靠历史汇率时，港币估值显示“未取得”；一次性特别股息不作为持续DDM起点。'));
      paragraph('统一研究假设：预测5年、永续增长2%；悲观股息增长3%／权益成本11%，中性5%／10%，乐观7%／9%，压力−1%／13%。这些是假设情景，不是当年市场预期。');
    }
    const details=make('details');details.append(make('summary','逐年核验来源、币种与股数口径'));
    for(const row of rows){
      const item=make('section');item.append(make('h4',String(row.year)+' 年原始披露'),make('p',row.basis),make('p',row.shares_basis));
      const refs=make('p');link(refs,'股息原文',row.source);link(refs,'财务摘要',row.financial_summary_source);link(refs,'期末股数',row.shares_source);link(refs,'发布日期证据',row.publication_source);item.append(refs);
      const fx=row.fx||{};item.append(make('p',fx.status==='available'?`${fx.provider} · ${fx.date} · ${fx.formula}。${fx.note}`:fx.reason||'历史汇率尚未核验'));
      const source=make('p');link(source,'官方历史汇率序列',fx.source);item.append(source);
      const dividendFx=row.dividend_fx||{};
      if(dividendFx.status==='identity')item.append(make('p',dividendFx.note));
      else if(dividendFx.status==='available')item.append(make('p',`股息换汇：${dividendFx.provider} · ${dividendFx.date} · ${dividendFx.formula}。${dividendFx.note}`));
      else item.append(make('p','股息换汇：'+(dividendFx.reason||'未取得可靠历史汇率')));
      if(Number.isFinite(row.excluded_special_dps))item.append(make('p',`排除的一次性特别股息：${number(row.excluded_special_dps,6)} ${row.dividend_currency}/普通股；不计入持续DDM。`));
      if(row.gaps?.length)item.append(make('p','仍待补齐：'+row.gaps.join('；')));
      item.append(make('p','原始文件 SHA-256：'+(row.content_hash||'未取得')));details.append(item);
    }
    box.append(details);
    if(result.skipped_years?.length){const gaps=make('details');gaps.append(make('summary',`未覆盖年份（${result.skipped_years.length} 年）`));
      result.skipped_years.forEach(r=>gaps.append(make('p',`${r.year}：${(r.missing||[]).join('；')}`)));box.append(gaps);}
    paragraph('交易收益回测仍未开放：'+(result.strategy_blockers||[]).join('；'));
  };
})();
