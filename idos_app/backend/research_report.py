"""Deterministic evidence-first report shared by UI, chat and export."""
import hashlib
import json
import re
from datetime import datetime,timezone
from upgrade.engine import evaluate

MANAGEMENT=['董事长、CEO、CFO及任期','持股、激励、稀释与利益冲突','历史承诺与实际兑现','并购、回购、分红和扩产回报','关联交易、审计与披露','核心人员变动与接班梯队','人才培养和创始人依赖']
SECTIONS=['数据完整性与口径','一页研究结论','商业模式与价值链','行业、竞争与市场边界','产品、地区、渠道与经营驱动','管理层与公司治理','财务质量与资本配置','SWOT 与 TOWS','市场预期与研究分歧','估值与反向估值','失败路径与反对证据','组合约束与仓位','跟踪指标与下一步研究','来源、假设与版本','市场、政策与业务传导']

QUESTIONS={
 '商业模式与价值链':['收入来自哪些客户、产品和合同？利润由销量、价格还是服务贡献？','分部是否包含金融业务、合营投资或内部交易？集团估值是否需要拆分？'],
 '行业、竞争与市场边界':['竞争优势对应什么可观测证据：成本、技术、转换成本还是渠道？','产能、需求和价格处于什么阶段？哪些竞争者会破坏利润？'],
 '产品、地区、渠道与经营驱动':['拆解销量×单价、产品结构、地区和毛利率；列出缺失分部数据。'],
 '市场预期与研究分歧':['比较同一预测年度的收入、利润、估值假设和报告日期，禁止把评级平均当共识。','区分论证质量与事后收益；用已到期预测检验误差，不使用未来信息。'],
 '失败路径与反对证据':['列出最强反对论点、传导路径、最先出现的指标和论点失效条件。'],
 'SWOT 与 TOWS':['需要S/W/O/T证据及SO/ST/WO/WT的交叉逻辑；资料不足的象限明确待补。'],
}


def analytical_rows(stock):
    """Only observable arithmetic and explicitly conditional research implications."""
    rows=[]
    def add(section,claim,**detail):
        rows.append({'section':section,'claim':claim,'source':'本次财报接口快照及原始表',
            'as_of':stock.get('report_date'),'kind':'确定性推导 / 条件分析，原始数据未独立核验',**detail})
    ocf,capex,profit=stock.get('ocf'),stock.get('capex'),stock.get('net_income')
    if isinstance(ocf,(int,float)) and isinstance(capex,(int,float)):
        gap=ocf-capex
        add('财务质量与资本配置',f'经营现金流减资本支出为 {gap:,.2f} {stock.get("financial_currency","")}。此值不自动等于FCFF。',
            mechanism='支出与经营现金流比较；需拆分维护性与扩张性资本支出',variable='资本支出、融资需求',indicator='经营现金流−资本支出',falsifier='期间、币种或支出归类不一致')
        if gap<0:
            add('SWOT 与 TOWS','W：本期经营现金流不足以覆盖资本支出；不能仅凭这一期断言企业长期经营失败。',swot_type='W',
                mechanism='持续缺口可能增加融资需求；新增产能回报需跟踪',variable='FCFF、净债务、稀释',indicator='连续年度现金缺口和项目回报',falsifier='扩产投产后现金流足以覆盖维护及扩张支出')
            add('失败路径与反对证据','待验证压力情景：若融资收紧且现金缺口持续，评估分期投资和非核心资产处置；融资收紧尚未被本快照证实。',
                mechanism='已知现金缺口×假设融资压力，减少外部融资依赖',variable='资本开支、融资成本',indicator='债务到期结构、授信与项目回收',falsifier='融资条件稳定且项目回报经验证高于资本成本')
            add('失败路径与反对证据','需要检验：项目回报低于资本成本→现金缺口持续→债务或稀释增加。当前是待验证风险路径，不是已发生事实。',
                mechanism='投资回报与融资压力传导',variable='ROIC、净债务',indicator='项目投产进度、利用率、利息负担',falsifier='新增项目产生覆盖资本成本的可持续现金回报')
    history=sorted([h for h in stock.get('history',[]) if isinstance(h.get('year'),int)],key=lambda h:h['year'])
    if len(history)>=2:
        before,after=history[-2:]
        if after['year']==before['year']+1:
            for key,label in [('revenue','收入'),('net_income','归母净利润')]:
                old,new=before.get(key),after.get(key)
                if isinstance(old,(int,float)) and isinstance(new,(int,float)) and old>0:
                    add('财务质量与资本配置',f'{after["year"]} 年{label}较 {before["year"]} 年变动 {(new/old-1)*100:.2f}%。',
                        mechanism='同年度口径同比推导，不能由同比单独判断增长持续性',variable=key,indicator='分部增长、一次性损益',falsifier='出现重述、合并范围或口径改变')
    return rows

def build(p, *, freeze_industry=True):
    stock=p.get('stock'); assumptions=p.get('assumptions',{})
    if not isinstance(stock,dict) or not stock.get('code') or not isinstance(assumptions,dict):raise ValueError('需要公司数据与假设对象')
    evidence=p.get('evidence',[])
    if not isinstance(evidence,list) or len(evidence)>100:raise ValueError('证据最多100条')
    clean=[]
    for e in evidence:
        if not isinstance(e,dict) or e.get('section') not in SECTIONS or not e.get('claim') or not e.get('source'):raise ValueError('证据需章节、主张、来源')
        clean.append({k:e.get(k) for k in ('section','claim','source','as_of','kind','mechanism','variable','indicator','falsifier','management_topic','evidence_ids','swot_type','tows_type','supporting_quote','counterargument','strategy_refs','claim_type','citation_check','semantic_check','counterargument_kind','counter_evidence_ids','counter_quote','argument','review_status','page_anchors','candidate_id','evidence_card_ids','review_decision','review_reason','strategy_ref','strategy_refs_original','premise_quotes','final_review_decision','final_review_reason','reused_from','reuse_check','review_metadata_recovered_from_audit')})
    clean.extend(analytical_rows(stock))
    for e in clean:
        if e['section']=='管理层与公司治理' and e.get('management_topic') not in MANAGEMENT:
            groups=[(('激励','期权','持股','薪酬'),MANAGEMENT[1]),(('并购','回购','分红','扩产'),MANAGEMENT[3]),
                    (('关联','审计','独立董事','控股股东','担保','占用'),MANAGEMENT[4]),(('变动','聘任','离任'),MANAGEMENT[5]),(('董事长','总经理','财务负责人'),MANAGEMENT[0])]
            e['management_topic']=next((topic for words,topic in groups if any(w in e['claim'] for w in words)),None)
    result=evaluate(stock,assumptions,p.get('channel',{}))
    # Derived financial facts retain the original data mode and reporting period.
    for key,label in [('revenue','收入'),('net_income','归母净利润'),('fcf','自由现金流'),('net_debt','净债务'),('roe','ROE')]:
        if stock.get(key) is not None:
            if key == 'roe':
                from overview_metrics import ratio_context
                context=ratio_context(stock,key)
                clean.append({'section':'财务质量与资本配置','claim':context['label']+'：'+str(stock[key])+'%；'+context['note'],
                    'source':context['source'],'as_of':context['period'],'kind':'接口或算术参考值，未独立核验',
                    'mechanism':'指标期间与平均或期末净资产口径需分别核验','variable':key,'indicator':context['label'],
                    'falsifier':'发现期间、净资产口径或利润归属不一致时重新核对'})
                continue
            clean.append({'section':'财务质量与资本配置','claim':label+'：'+str(stock[key]),'source':'原数据接口 / '+str(stock.get('data_source') or '来源未标注'),'as_of':stock.get('report_date'),'kind':'接口值，未独立核验','mechanism':'需结合财报口径与现金流质量复核','variable':key,'indicator':label,'falsifier':'发现口径、归属或时点不一致时重新计算'})
    sections=[]
    for name in SECTIONS:
        rows=[e for e in clean if e['section']==name]
        status=('模型已计算，假设未校准' if any(m.get('status')=='ok' for m in result['models']) else '模型缺少必要输入，尚未算出估值') if name=='估值与反向估值' else '已有参考资料，待核验' if rows else '待研究：以下问题尚缺证据'
        if name=='数据完整性与口径':status='字段覆盖、计算口径与对账结果如下；取得数据不代表已经核验'
        if name=='来源、假设与版本':status='保留本次快照、来源及假设，支持复查'
        sections.append({'title':name,'evidence':rows,'status':status,'questions':MANAGEMENT if name=='管理层与公司治理' else QUESTIONS.get(name,[])})
    report={'schema':'idos-report/2','created_at':datetime.now(timezone.utc).isoformat(),'company':{k:stock.get(k) for k in ('code','name','currency','data_source','report_date','as_of')},'sections':sections,'valuation':result,'snapshot':{'stock':stock,'assumptions':assumptions,'channel':p.get('channel',{})},'note':'结构化研究报告；未提供证据的章节保持未知。用户填写的来源不代表已独立核验。投资流派是分析框架，不代表真实人物评价。'}
    if freeze_industry:
        from industry_panorama import attach_competition
        from report_reader import frozen_view
        report['industry_panorama'] = attach_competition(frozen_view(report)['industry_panorama'], report)
    report['version']=hashlib.sha256(json.dumps(report,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    def cell(v):
        text=str(v if v is not None else '未提供').replace('|','／').replace('\n',' ')
        return re.sub(r'https?://[^\s；]+',lambda m:'[来源]('+m[0]+')',text)
    lines=['# IDOS 研究报告：'+str(stock.get('name') or stock['code']),report['note'],'版本：'+report['version']]
    for sec in sections:
        lines+=['\n## '+sec['title'],sec['status']]
        for q in sec['questions']:
            if sec['title']=='管理层与公司治理':
                matches=[e for e in sec['evidence'] if e.get('management_topic')==q]
                lines.append('- '+q+'：'+('下方已有相关证据及分析' if matches else '专项证据不足，暂时无法判断；列入后续核验'))
            else:
                # Research prompts are not management topics. A failed topic equality
                # check cannot establish that the company has not disclosed evidence.
                lines.append('- 研究问题：'+q)
        for e in sec['evidence']:
            lines.append('资料性质：'+str(e.get('kind') or '用户材料，未核验'))
            lines+=['- '+str(e['claim']),'  来源：'+cell(e['source'])+'；日期：'+str(e.get('as_of') or '未提供'),'  机制/变量/观察指标/推翻条件：'+' / '.join(str(e.get(k) or '待补') for k in ('mechanism','variable','indicator','falsifier'))]
            if e.get('supporting_quote'):lines.append('  可定位摘录：'+str(e['supporting_quote']))
            if e.get('counterargument'):lines.append('  反对论点：'+str(e['counterargument']))
        if sec['title']=='估值与反向估值':
            for m in result.get('models',[]):
                lines+=['### '+m['model'],'定位：'+str(m.get('role') or '待评估')+'；'+str(m.get('suitability_reason') or ''),str(m.get('formula') or m.get('reason') or ''),'基准值：'+(str(m['value'])+' '+str(m.get('currency') or result.get('currency'))+'/股' if m.get('value') is not None else '未计算：'+str(m.get('reason') or '必要输入不足'))]
                for s in m.get('scenarios',[]):lines.append('- '+s['label']+'：'+str(s.get('value'))+'；'+str(s.get('reason') or s.get('status')))
                lines += ['\n| 参数 | 实际值 | 性质 | 来源 / 日期 |','| --- | --- | --- | --- |']
                for e in m.get('evidence',[]):
                    lines.append('| '+' | '.join(cell(x) for x in (e.get('key'),e.get('value'),e.get('kind'),str(e.get('source'))+' / '+str(e.get('as_of'))))+' |')
                lines += ['\n| 敏感变量 | 变动 | 重算每股值 | 每股差额 |','| --- | --- | --- | --- |']
                for e in m.get('sensitivity',[]):
                    lines.append('| '+' | '.join(cell(x) for x in (e.get('parameter'),e.get('change'),e.get('value'),e.get('delta')))+' |')
                lines.append('\n反向估值：'+'；'.join(k+'：'+cell(v) for k,v in (m.get('reverse_valuation') or {}).items()))
                lines.append('分布限制：'+str((m.get('distribution') or {}).get('note','尚未校准')))

        if sec['title']=='一页研究结论':
            available=[m['model'] for m in result.get('models',[]) if m.get('status')=='ok']
            lines.append('本次可计算模型：'+('、'.join(available) or '无，待补数据')+'。财务与行情日期：'+str(stock.get('report_date') or '未提供')+' / '+str(stock.get('as_of') or '未提供')+'；数据模式：'+str(stock.get('data_source'))+'。')
            lines.append('主要待核验事项：经营驱动、管理层资本配置与情景参数。模型结果不能替代这些证据。')
        if sec['title']=='来源、假设与版本':
            lines.append('计算快照：'+str(result.get('snapshot_hash'))+'；公式版本：'+str(result.get('schema_version'))+'。每个模型输入及来源见估值章节；完整快照随JSON导出。')
        if sec['title']=='跟踪指标与下一步研究':lines.append('下一步：补齐影响估值最大的未知证据；为论点设置目标期和推翻条件后进入研究复盘。当前不自动输出买卖指令。')
        if sec['title']=='数据完整性与口径':
            from research_pack import applicable_fields
            FIELDS=applicable_fields(stock)
            missing=[label for key,label in FIELDS.items() if stock.get(key) is None]
            lines.append('核心字段 '+str(len(FIELDS)-len(missing))+'/'+str(len(FIELDS))+'；缺失：'+('、'.join(missing) or '无')+'。字段数量不代表可信度。')
            lines.append('报价币种：'+str(stock.get('currency'))+'；财报币种：'+str(stock.get('financial_currency') or '待核验')+'；'+str(stock.get('currency_note') or '需要同口径核验。'))
            for r in stock.get('raw_reports',[]):lines.append('- 原始表：'+r['provider']+' / '+r['table']+'；记录ID：'+r['id'])
            for metric,c in stock.get('calculations',{}).items():
                if stock.get('is_financial'):continue
                labels=c.get('input_labels',{})
                def amount(value):return '未取得' if value is None else f'{value:,.2f}' if isinstance(value,(int,float)) else str(value)
                title='FCFF 财报研究起点' if metric=='fcff_estimate' else metric.upper()
                lines.extend(['### '+title+' 推导与核验',c['formula'],c['status'],
                              '\n| 财报项目 / 假设 | 本次采用值 |','| --- | --- |'])
                for key,value in c['inputs'].items():
                    formatted=f'{value:.4%}' if key in ('normalized_tax_rate','historical_tax_rate') and isinstance(value,(int,float)) else amount(value)
                    lines.append('| '+labels.get(key,key)+' | '+formatted+' |')
                lines.extend(['\n金额币种：'+str(c.get('currency') or '待核验'),
                    '计算值：'+amount(c.get('calculated_value'))+'；披露值：'+amount(c.get('reported_value'))+'；差额：'+amount(c.get('difference')),
                    '缺项：'+('、'.join(labels.get(key,key) for key in c.get('missing',[])) or '无')+'；'+c['verification']])
                if c.get('bridge_formula'):
                    lines.append('上游推导：'+c['bridge_formula'])
                    for key,value in c.get('bridge_inputs',{}).items():lines.append('- '+labels.get(key,key)+'：'+amount(value))
            for c in stock.get('cross_checks',[]):lines.append('- '+c['field']+'：'+c['status']+'；差额 '+str(c['difference'])+'；报告期 '+str(c['period']))
        if sec['title']=='财务质量与资本配置' and stock.get('history'):
            lines.extend(['\n| 年份 | 收入 | 归母净利润 | 经营现金流 | 资本支出 |','| --- | --- | --- | --- | --- |'])
            for h in stock['history']:lines.append('| '+' | '.join(cell(h.get(k)) for k in ('year','revenue','net_income','ocf','capex'))+' |')
        if sec['title']=='市场预期与研究分歧':lines.append('反向估值须固定其他参数后求解一个变量；市场价格不能唯一确定增长、利润率和终值倍数。未取得一致预期时不虚构市场预测。')
        if sec['title']=='组合约束与仓位':lines.append('需要现有持仓、最大可接受损失、流动性与共同压力情景。未校准的估值情景概率不能充当凯利胜率；未提供组合输入时不输出个性化仓位。')
    from financial_quality import build_financial_quality
    report['financial_quality']=build_financial_quality(stock)
    report['audit_markdown']='\n'.join(lines)
    from report_reader import compose
    report['reader_markdown'],report['strategy_coverage']=compose(report)
    report['markdown']=report['reader_markdown']+'\n\n'+report.get('strategy_markdown','')+'\n\n# 核验附录\n\n'+report['audit_markdown']
    return report
