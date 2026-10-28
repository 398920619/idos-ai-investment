"""Review conditions supplement arithmetic; missing claims are never verified zero."""
GROWTH_NOTE='预测增长默认 8% 是未校准的研究情景，不从 ROE×留存率自动推导 FCFF；WACC、权益成本、参考倍数同样需要独立依据。用户填写或保存版本中的假设按原值重算。'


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
            if '假设' in str(row.get('kind')) and (not row.get('source') or row['source']=='无外部取值证据'):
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
