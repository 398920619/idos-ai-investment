"""Optional UE working papers. Never overwrite legacy stage inputs or metrics."""
import calendar
import math
import re

STAGES=('current','breakeven','mature')
NAMES={'current':'当前','breakeven':'盈亏平衡','mature':'终局/成熟'}
DRIVERS={
 'retail':('订单',('daily_visitors','conversion','operating_days')),
 'restaurant':('人次',('tables','turns_per_day','guests_per_table','operating_days')),
 'manufacturing':('件',('daily_capacity','utilization','yield_rate','operating_days')),
}
DRIVER_LABELS={'daily_visitors':'日均进店客流','conversion':'成交转化率','operating_days':'本期间营业天数',
 'tables':'桌数','turns_per_day':'每日翻台次数','guests_per_table':'每桌平均人数',
 'daily_capacity':'日设计产能','utilization':'产能利用率','yield_rate':'良品率'}
CASH_FIELDS={'volume':'交易量','unit_price':'单位净收入','variable_cost_per_unit':'单位现金变动成本',
 'fixed_cost':'现金固定费','expansion_cost':'扩容新增经营费','tax_cash':'现金税费',
 'maintenance_capex':'维护资本支出','growth_capex':'扩张资本支出',
 'working_capital_increase':'营运资金增加（回收填负）','financing_cash_flow':'融资净流入（偿还填负）'}


def _obj(value):
    if not isinstance(value,dict):raise ValueError('UE明细必须为对象')
    return value


def normalize(payload):
    from business_research import _text,_number,_source
    p=_obj(payload);out={'schema':'business-detail/1','stages':{}}
    def scope(value):
        v=_obj(value or {})
        return {k:_text(v.get(k),300) for k in ('period','currency','unit')}
    for key in STAGES:
        s=_obj(_obj(p.get('stages') or {}).get(key) or {})
        costs=s.get('costs') or []
        if not isinstance(costs,list) or len(costs)>24:raise ValueError('每阶段最多24项成本明细')
        complete=_obj(s.get('complete') or {})
        if any(type(complete.get(k,False)) is not bool for k in ('unit_variable','period_fixed')):raise ValueError('成本覆盖确认必须为布尔值')
        n={'scope':scope(s.get('scope')),'costs':[],
           'complete':{k:complete.get(k,False) for k in ('unit_variable','period_fixed')}}
        for c in costs:
            c=_obj(c);kind=c.get('kind','unit_variable')
            if kind not in ('unit_variable','period_fixed'):raise ValueError('明细只包括单位现金变动成本或期间现金固定费；资本投入、税费不得混入')
            n['costs'].append({'name':_text(c.get('name'),100),'kind':kind,
              'amount':_number(c.get('amount'),'成本明细'),'source':_source(_obj(c.get('source') or {}))})
        d=_obj(s.get('driver') or {});mode=d.get('mode','')
        if mode not in ('',*DRIVERS):raise ValueError('经营驱动类型不支持')
        values=_obj(d.get('values') or {})
        n['driver']={'mode':mode,'values':{},'source':_source(_obj(d.get('source') or {}))}
        # Preserve inactive template drafts; only the selected template participates.
        for field in DRIVER_LABELS:
            maximum=1 if field in ('conversion','utilization','yield_rate') else 366 if field=='operating_days' else 1e18
            n['driver']['values'][field]=_number(values.get(field),'经营驱动.'+field,maximum=maximum)
        out['stages'][key]=n
    c=_obj(p.get('cash_path') or {});rows=c.get('rows') or []
    if not isinstance(rows,list) or len(rows)>60:raise ValueError('动态现金路径最多60个月，不自动插值')
    out['cash_path']={'currency':_text(c.get('currency'),30),'unit':_text(c.get('unit'),100),
      'opening_cash':_number(c.get('opening_cash'),'路径开始现金'),
      'initial_investment':_number(c.get('initial_investment'),'路径期初现金投入'),
      'initial_source':_source(_obj(c.get('initial_source') or {})),'rows':[]}
    for row in rows:
        row=_obj(row);stage=row.get('stage','')
        if stage not in ('',*STAGES):raise ValueError('现金月份的经营状态无效')
        n={'month':_text(row.get('month'),20),'stage':stage,'source':_source(_obj(row.get('source') or {}))}
        for field in CASH_FIELDS:
            n[field]=_number(row.get(field),'现金路径.'+field,minimum=-1e18 if field in ('working_capital_increase','financing_cash_flow') else 0)
        out['cash_path']['rows'].append(n)
    return out


def _checked(value):
    if not math.isfinite(value) or abs(value)>1e30:raise ValueError('UE明细计算溢出，请核对数量级')
    return value


def _same_scope(scope,stage):
    return all(scope.get(k) and scope[k]==stage.get(k) for k in ('period','currency','unit'))


def analyse(normalized):
    if normalized['company']['template']=='financial':
        return {'status':'not_applicable','reason':'银行/保险不适用订单UE或此现金路径；未执行普通企业推导'}
    detail=normalized['operating_detail'];result={'schema':'business-detail/1','stages':{}}
    for key in STAGES:
        s=detail['stages'][key];base=normalized['stages'][key];issues=[];scope_ok=_same_scope(s['scope'],base)
        active=bool(s['costs'] or s['driver']['mode'])
        if active and not scope_ok:issues.append('明细期间、币种或交易单位与本阶段不同/缺失；先确认口径，不进行换算或应用')
        derived={};totals={};reconciliation=[]
        for kind,field in [('unit_variable','variable_cost_per_unit'),('period_fixed','fixed_cost')]:
            rows=[r for r in s['costs'] if r['kind']==kind]
            valid=bool(rows) and all(r['name'] and r['amount'] is not None for r in rows)
            subtotal=_checked(sum(r['amount'] for r in rows)) if valid and scope_ok else None
            totals[kind]=subtotal
            if rows and not valid:issues.append('成本名称或金额缺失，不能把未填成本当零')
            if rows and not s['complete'][kind]:issues.append('成本覆盖未确认：仅为小计，不代表全部成本')
            if subtotal is not None and s['complete'][kind]:derived[field]=subtotal
            original=base.get(field)
            reconciliation.append({'field':field,'subtotal':subtotal,'base_value':original,
               'difference':_checked(subtotal-original) if subtotal is not None and original is not None else None,
               'complete':s['complete'][kind] and valid and scope_ok})
        driver=s['driver'];volume=None
        if driver['mode']:
            unit,fields=DRIVERS[driver['mode']]
            if base['unit']!=unit:issues.append('驱动输出单位为'+unit+'，必须与本阶段交易单位完全一致；不把人次当订单')
            values=[driver['values'][f] for f in fields]
            if any(v is None for v in values):issues.append('经营驱动参数未齐，不补客流、转化率或营业天数')
            elif scope_ok and base['unit']==unit:
                volume=_checked(math.prod(values));derived['volume']=volume
                match=re.fullmatch(r'(\d{4})-(\d{2})',base['period'])
                if match and 1<=int(match[2])<=12 and int(match[1])>=1 and driver['values']['operating_days']>calendar.monthrange(int(match[1]),int(match[2]))[1]:
                    issues.append('营业天数超过所声明月份的日历天数，驱动不参与应用');derived.pop('volume',None);volume=None
        if volume is not None and base.get('capacity_units') is not None and volume>base['capacity_units']:
            issues.append('驱动交易量超过所填产能；此条件数量不代表可实现销量')
        result['stages'][key]={'scope_ok':scope_ok,'issues':list(dict.fromkeys(issues)),
          'cost_subtotals':totals,'reconciliation':reconciliation,'driver_volume':volume,'derived':derived,
          'driver_formula':' × '.join(DRIVER_LABELS[f] for f in DRIVERS[driver['mode']][1]) if driver['mode'] else '',
          'note':'明细与驱动仅核对，不自动替换UE。确认完整成本也不等于来源已独立核验；不同阶段不默认改善。'}
    result['cash_path']=_cash_path(detail['cash_path'],normalized)
    return result


def _cash_path(c,normalized):
    issues=[];output=[];chain=True;previous=None
    if not c['rows']:return {'status':'empty','rows':[],'issues':['尚未填写逐月路径，不从三个静态状态插值'],'summary':{}}
    context_ok=bool(c['currency'] and c['unit'] and c['currency']==normalized['company']['currency'] and c['unit']==normalized['company']['unit'])
    if not context_ok:
        issues.append('现金路径币种或交易单位与经营研究不一致；不自动换算');chain=False
    if c['opening_cash'] is None or c['initial_investment'] is None:
        issues.append('初始现金和期初投入须明确填写，无则明确填0');chain=False
    balance=_checked(c['opening_cash']-c['initial_investment']) if chain else None
    project=-c['initial_investment'] if chain else None
    low=balance;first=None;reversed_after=False
    for i,row in enumerate(c['rows']):
        gaps=[]
        if not context_ok:gaps.append('路径币种/交易单位尚未核对，不计算本月金额')
        match=re.fullmatch(r'(\d{4})-(\d{2})',row['month'])
        index=int(match[1])*12+int(match[2])-1 if match and 1900<=int(match[1])<=2200 and 1<=int(match[2])<=12 else None
        if index is None:gaps.append('月份须为YYYY-MM')
        if i and (index is None or previous is None or index!=previous+1):gaps.append('月份重复、乱序或断档，不跨缺月累计现金')
        previous=index
        if row['stage'] not in STAGES:gaps.append('须明确当前、盈亏平衡或终局状态')
        elif normalized['stages'][row['stage']]['unit']!=c['unit'] or normalized['stages'][row['stage']]['currency']!=c['currency']:
            gaps.append('所标经营状态的币种/交易单位不同，不能混算路径')
        missing=[CASH_FIELDS[f] for f in CASH_FIELDS if row[f] is None]
        if missing:gaps.append('未填：'+'、'.join(missing)+'；未知不按0')
        flow=None;profit=None
        if not gaps:
            profit=_checked(row['volume']*(row['unit_price']-row['variable_cost_per_unit'])-row['fixed_cost']-row['expansion_cost'])
            flow=_checked(profit-row['tax_cash']-row['maintenance_capex']-row['growth_capex']-row['working_capital_increase'])
        if gaps:chain=False;issues.extend(row['month']+'：'+g for g in gaps)
        if chain:
            project=_checked(project+flow);balance=_checked(balance+flow+row['financing_cash_flow']);low=min(low,balance)
            if c['initial_investment']>0 and project>=0 and first is None:first=row['month']
            if first and project<0:reversed_after=True
        output.append({'month':row['month'],'stage':row['stage'],'issues':gaps,'operating_cash_profit':profit,
          'project_cash_flow':flow,'financing_cash_flow':row['financing_cash_flow'],
          'cash_balance':balance if chain else None,'cumulative_project_cash':project if chain else None})
    summary=({'ending_cash':balance,'peak_funding_gap':max(0,-low),
      'first_project_recovery_month':first,'reversed_after_recovery':reversed_after,'ending_project_cash':project}
      if chain else {})
    return {'status':'calculated_with_assumptions' if chain else 'partial','rows':output,'issues':issues,'summary':summary,
      'formula':'项目现金近似=交易量×(单位净收入−单位现金成本)−固定费−扩容经营费−现金税−维护资本支出−扩张资本支出−营运资金增加；现金余额另计融资净流入',
      'note':'逐月独立输入，不自动沿用/插值阶段数值。期初投入勿与月度资本支出或营运资金重复；销量、融资能否实现仍待验证；资金缺口仅按期初/月末观察，不反映月内收付峰值。融资不计入项目回本；首次收回后可能再次为负。不是完整FCFF、IRR或投资胜率；缺失后续累计留空。'}


def markdown(model):
    r=model.get('operating_detail')
    if not r:return ''
    if r.get('status')=='not_applicable':return '### 经营明细与动态现金路径\n\n'+r['reason']
    d=model['input']['operating_detail']
    # Export renderers escape their own target format. Pre-escaping here causes
    # literal entities in Word/PDF; keep Markdown table rows contiguous below.
    def text(x):return str(x if x is not None else '缺失').replace('|','｜').replace('\n',' ')
    def source(s):return '性质：'+text(s['verification'])+'；来源：'+text(s.get('source') or '未提供')+'；日期：'+text(s.get('date') or '未提供')+'；原文/假设：'+text(s.get('quote') or s.get('note') or '未提供')
    lines=['### 可选经营明细与动态现金路径','新明细未自动改写UE；来源待核验，结果为条件计算。']
    for key in STAGES:
        s=d['stages'][key];a=r['stages'][key];lines+=['### '+NAMES[key]+'成本与经营驱动','口径：'+'；'.join(label+' '+text(s['scope'][f] or '未确认') for f,label in [('period','期间'),('currency','币种'),('unit','交易单位')])]
        for row in s['costs']:lines+=['- '+text(row['name'])+'；'+('单位现金变动成本' if row['kind']=='unit_variable' else '期间现金固定费')+'='+text(row['amount']),source(row['source'])]
        for row in a['reconciliation']:lines.append('- '+{'variable_cost_per_unit':'每笔现金变动成本','fixed_cost':'期间现金固定费'}[row['field']]+'：明细小计 '+text(row['subtotal'])+'；UE原输入 '+text(row['base_value'])+'；差额 '+text(row['difference'])+'；完整覆盖 '+('已确认，来源仍待核验' if row['complete'] else '未确认'))
        if s['driver']['mode']:lines+=['驱动：'+a['driver_formula']+'；条件交易量 '+text(a['driver_volume']),'驱动输入：'+'；'.join(DRIVER_LABELS[f]+' '+text(s['driver']['values'][f]) for f in DRIVERS[s['driver']['mode']][1]),source(s['driver']['source'])]
        lines.extend('- '+text(g) for g in a['issues'])
    cash=r['cash_path'];lines+=['### 逐月现金路径',cash.get('formula',''),cash.get('note',''),'币种/单位：'+text(d['cash_path']['currency'])+'/'+text(d['cash_path']['unit']),
      '路径开始现金：'+text(d['cash_path']['opening_cash'])+'；期初投入：'+text(d['cash_path']['initial_investment']),source(d['cash_path']['initial_source']),
      '| 月份 | 状态 | 项目现金近似 | 融资净流入 | 现金余额 | 累计项目现金 |','|---|---|---|---|---|---|']
    for row in cash['rows']:lines.append('| '+' | '.join(text(NAMES.get(row[k],'未指定状态') if k=='stage' else row[k]) for k in ('month','stage','project_cash_flow','financing_cash_flow','cash_balance','cumulative_project_cash'))+' |')
    summary=cash['summary']
    lines+=['路径结论：'+('；'.join(['期末现金 '+text(summary['ending_cash']),'期初/月末可见资金缺口（不含月内峰值） '+text(summary['peak_funding_gap']),
       '首次项目收回投入月份 '+text(summary['first_project_recovery_month'] or '所填路径内未达到/期初投入为0，不定义回本月份'),
       '首次收回后再度为负 '+('是' if summary['reversed_after_recovery'] else '否'),'期末累计项目现金 '+text(summary['ending_project_cash'])]) if summary else '尚未形成完整累计结论')]
    for row in d['cash_path']['rows']:lines+=['月份 '+text(row['month'])+'独立输入：'+'；'.join(CASH_FIELDS[f]+' '+text(row[f]) for f in CASH_FIELDS),source(row['source'])]
    lines.extend('- '+text(g) for g in cash['issues'])
    return '\n'.join(lines)
