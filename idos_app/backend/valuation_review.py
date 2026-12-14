"""Review conditions supplement arithmetic; missing claims are never verified zero."""
from datetime import date
from math import isclose, isfinite
from statistics import median

DEFAULTS = {"years": 5, "growth": .08, "terminal_growth": .02, "wacc": .09,
            "cost_equity": .10, "sustainable_roe": .12, "terminal_roe": .10,
            "peer_pe": 20, "peer_ps": 3, "peer_pb": 1, "target_peg": 1,
            "earnings_growth": .15, "peer_ev_ebitda": 10, "cashflow_basis": "derived"}
GROWTH_NOTE='预测增长默认 8% 是未校准的研究情景，不从 ROE×留存率自动推导 FCFF；WACC、权益成本、参考倍数同样需要独立依据。用户填写或保存版本中的假设按原值重算。'

RATIONALE = {
    'growth':'对照销量、份额、利润率和再投资。行业增长不能直接当作现金流或股息增长。',
    'terminal_growth':'核对长期可持续增长与再投资能力，须低于相应折现率。',
    'wacc':'核对估值币种、同期无风险利率、风险溢价、债务成本与资本结构。',
    'cost_equity':'核对估值币种、无风险利率、市场风险溢价和权益风险暴露。',
    'sustainable_roe':'对照跨周期普通股回报率、资产质量及资本约束。',
    'terminal_roe':'核对竞争优势能维持多久以及长期资本回报率。',
    'years':'明确高增长能持续多久，并用披露期或行业周期验证。',
    'earnings_growth':'需同口径盈利预测，剔除一次性损益和低基数影响。',
    'target_peg':'需核对同业盈利增长期限和风险，PEG 等于 1 也不证明合理。',
    'fcff':'手工现金流优先于自动推导值，需核对与净债务、税率和再投资的口径。',
}


def _number(value):
    return type(value) in (float, int) and abs(value) < 1e100 and isfinite(value)


def _peer_median(stock, note, value):
    """Recheck arithmetic, never certify the external provenance of client data."""
    members = note.get('members')
    if not isinstance(members,list) or not 3 <= len(members) <= 5 or not _number(value):
        return None
    try:
        end = date.fromisoformat(str(note.get('as_of')))
    except ValueError:
        return None
    if (end.month,end.day)!=(12,31) or end.isoformat()!=stock.get('report_date'):
        return None
    seen = {str(stock.get('code','')).strip().upper()}
    sample = []
    for member in members:
        if not isinstance(member,dict): return None
        code = str(member.get('code') or '').strip().upper()
        multiple = member.get('value')
        if (not code or code in seen or member.get('report_date') != end.isoformat()
                or not _number(multiple) or multiple <= 0):
            return None
        seen.add(code)
        sample.append({'code':code,'value':multiple,'quote_time':member.get('quote_time')})
    if isclose(value, median(row['value'] for row in sample), rel_tol=1e-8):
        return sample
    return None


def parameter_evidence(stock, key, value, note, *, scenario=False):
    """Bind the explanation to the actual input, including a changed scenario."""
    row = dict(key=key, value=value, input_type='assumption', verification='unverified',
               source='无外部取值证据', as_of='未提供')
    reason = ('未取得可比样本、统计日期与口径，不能称为行业均值或合理倍数'
              if key.startswith('peer_') else RATIONALE.get(key,'单独核对预测期间、计算依据和业务适用性。'))
    if value is None:
        return dict(row, origin='absent',kind='未提供',reason='该项未填入，实际使用项见计算明细。')
    if scenario:
        return dict(row, origin='scenario',kind='情景假设',reason='相对基准已变动，基准来源不能证明此压力情景。')
    if key in ('cashflow_basis','funding_basis') or (key=='cashflow_factor' and value==1):
        return dict(row,origin='method',kind='计算设置',reason='仅说明算术处理方式。')
    if 'value' in note and note['value'] != value:
        return dict(row, origin='stale',kind='依据与取值不符',reason='原记录对应另一数值，已停止引用。'+reason)
    if key.startswith('peer_') and 'members' in note:
        members = _peer_median(stock,note,value)
        if not members:
            return dict(row,origin='stale',kind='样本待重选',reason='检查同年末样本、重复代码和中位数。'+reason)
        return dict(row,origin='peer_median',kind='所选样本中位数',members=members,
                    source='、'.join(r['code'] for r in members),as_of=note['as_of'],
                    reason='仅复算所选样本中位数。报价时点、同业可比性及财务口径未独立核验，不能称为行业均值。')
    source = str(note.get('source') or '').strip()
    if source and 'value' in note:
        return dict(row,origin='company_note' if note.get('basis')=='company' else 'user_note',
                    kind='公司资料推演（用户提供）' if note.get('basis')=='company' else '用户提供依据',
                    source=source[:600],as_of=str(note.get('as_of') or '未提供')[:32],
                    reason=str(note.get('reason') or reason)[:600], verification='用户填写来源仅作记录，系统未独立核验')
    if source:
        return dict(row,origin='unbound',kind='旧依据未绑定数值',source=source[:600],
                    as_of=str(note.get('as_of') or '未提供')[:32],reason='须核对该来源是否支持本次取值。'+reason)
    roe = stock.get('bank_model_roe')
    proof = (stock.get('field_provenance') or {}).get('bank_model_roe') or {}
    if (key=='sustainable_roe' and _number(roe) and value==round(roe/100,6)
            and proof.get('status')=='official_reference' and proof.get('source')
            and not proof.get('user_supplied') and key not in stock.get('user_overrides',[])
            and 'bank_model_roe' not in stock.get('user_overrides',[])
            and proof.get('observation_period')==stock.get('report_date') and stock.get('report_date')):
        return dict(row,origin='dated_reference',kind='历史普通股 ROE 参考',source=proof['source'],
                    as_of=stock['report_date'],reason='仅支持历史 ROE，不证明未来可持续。'+reason)
    defaults = stock.get('default_assumptions') or {}
    if DEFAULTS.get(key)==value and defaults.get(key,value)==value:
        return dict(row,origin='default',kind='默认研究假设',reason=reason)
    return dict(row,origin='custom',kind='自定义假设，待核验',reason=reason)


def bridge(stock, model):
    from equity_bridge import EV_MODELS
    if model not in EV_MODELS:return None
    proof=stock.get('field_provenance') or {}
    rows=[]
    for key,label in [('net_debt','净债务'),('equity_bridge_adjustment','其他权益扣减'),('shares','每股分母')]:
        meta=proof.get(key) or {}
        value=stock.get(key)
        rows.append({'key':key,'label':label,'value':value,'source':meta.get('source') or '来源待核验',
                     'period':meta.get('observation_period') or '期间未单列',
                     'basis':stock.get('equity_bridge_note') if key=='equity_bridge_adjustment' else stock.get('net_debt_note') if key=='net_debt' else stock.get('shares_source'),
                     'status':'未提供，不代表已核验为零' if value is None else '已用于算术，经济口径仍需核验'})
    gaps=list(stock.get('net_debt_unconfirmed_components') or [])
    for key,label in [('interest_bearing_debt','已取得债务小计'),('borrowings_total','披露借款合计'),('cash_for_debt_bridge','附注核对的抵扣现金'),
                      ('minority_equity','少数股东权益（合并口径）'),('other_equity_instruments','其他权益工具合计（归母口径）')]:
        if stock.get(key) is None:continue
        meta=proof.get(key) or {}
        rows.append({'key':key,'label':label,'value':stock[key],
                     'source':meta.get('source') or '同年度资产负债表已取得项目，完整性待核验',
                     'period':meta.get('observation_period') or stock.get('report_date'),
                     'basis':stock.get('cash_for_debt_bridge_note') if key=='cash_for_debt_bridge' else '桥接核验参考；是否计入以上扣减须查看其计算依据，不能重复扣减',
                     'status':'原币金额；账面值不等于公允价值'})
    for key in stock.get('equity_bridge_unconfirmed_components') or []:
        gaps.append({'minority_equity':'少数股东权益','other_equity_instruments':'其他权益工具合计'}.get(key,key)+'尚未确认，未纳入已取得项目小计')
    gaps += ['非经营投资及多余现金的价值、相关税负与现金流是否已包含，尚未完整核验；不自动加回账面资产',
             '少数股东权益、优先股及其他索偿权需与合并经营现金流匹配；账面值不自动等于公允价值',
             '股数需核对库存股、期后回购和潜在稀释；当前股数不是期间加权平均股数']
    return {'status':'conditional','title':'企业价值到普通股价值：条件性桥接','rows':rows,'gaps':gaps,
            'reference':stock.get('capital_structure_reference'),
            'note':'该结果只反映已纳入项目。缺项没有被证明为零，不能视作完整普通股公允价值；不得重复加回已含收益的投资或重复扣除租赁。'}


def assumptions(stock):
    return {'growth':{'kind':'research_assumption','default':.08,'note':GROWTH_NOTE},
            'sustainable_roe':{'kind':'dated_reference' if stock.get('bank_model_roe') is not None else 'research_assumption',
                               'note':'指定年报普通股 ROE 可作研究起点；接口未核验期间的 ROE 不自动作为可持续值。'}}


def report_review(report):
    documents=(report.get('collection') or {}).get('documents') or []
    evidence=[e for s in report.get('sections',[]) for e in s.get('evidence',[]) if e.get('claim')]
    missing_dates=sum(not d.get('published_at') for d in documents if not d.get('metadata_only'))
    missing_counter=sum(not (e.get('counterargument') or (e.get('argument') or {}).get('alternative_explanation')) for e in evidence)
    missing_test=sum(not (e.get('falsifier') or (e.get('argument') or {}).get('falsifier')) for e in evidence)
    issues=[]
    for d in documents:
        if not d.get('metadata_only') and not d.get('published_at'):
            issues.append({'title':d.get('title') or d.get('id') or '未命名来源','source':d.get('url'),
                           'missing':['发布日期'],'action':'从发行人公告或交易所发布记录核对；不把报告期当发布日期'})
    for section in report.get('sections',[]):
        for e in section.get('evidence',[]):
            if not e.get('claim'):continue
            arg=e.get('argument') or {};gaps=[]
            if not (e.get('counterargument') or arg.get('alternative_explanation')):gaps.append('替代解释')
            if not (e.get('falsifier') or arg.get('falsifier')):gaps.append('可证伪条件')
            if gaps:issues.append({'title':str(section.get('title') or '')+'：'+str(e['claim']),
                                  'missing':gaps,'action':'补充可定位反方证据或明确待验证假设；不自动编写事实'})
    assumption_gaps={}
    for model in (report.get('valuation') or {}).get('models',[]):
        for row in model.get('evidence') or []:
            if row.get('origin') in ('method','absent') or row.get('key') in ('cashflow_basis','funding_basis'):continue
            if row.get('origin') in ('stale','unbound') or ('假设' in str(row.get('kind')) and (not row.get('source') or row['source']=='无外部取值证据')):
                key=str(row.get('key'));assumption_gaps.setdefault(key,[]).append(model['model'])
    for key,models in assumption_gaps.items():
        issues.append({'title':'参数 '+key+'（'+ '、'.join(dict.fromkeys(models))+'）','missing':['外部取值依据'],
                       'action':'补充预测期间、公司经营依据或同口径样本；默认值不自动变成经校准预测'})
    return {'status':'requires_review','note':'结构完整和引文可定位不等于事实、因果关系或策略可行性已独立验证。',
            'issues':issues,
            'items':[f'{missing_dates} 份正文来源缺少明确发布日期；不能据此建立历史可知时点',
                     f'{missing_counter} 条论点未单列替代解释；{missing_test} 条未单列可证伪条件',
                     '同行比较须统一业务、期间、币种与会计口径；未取得同口径样本时不宣称相对优势',
                     'TOWS 属于策略假设，执行成本、资源约束及经营效果需要额外证据，不能按栏目齐全判定可执行']}
