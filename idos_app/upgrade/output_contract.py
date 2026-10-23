"""Common output metadata, numerical sensitivity and reverse valuation conditions."""
import copy
import hashlib
import json
import math
from datetime import datetime,timezone

def attach(result,s,a,channel,calculate):
    from upgrade.research import MODEL_KEYS
    snapshot={'stock':s,'assumptions':a,'channel':channel or {}}
    # Diagnostics must use the same effective baseline as enrich().
    center=a.get('scenarios',{}).get('base',{})
    s={**s,**center.get('stock',{})}
    a={**a,**center.get('assumptions',{})}
    result.update(schema_version='idos-valuation/2',valuation_date=s.get('as_of'),target_horizon_years=a.get('forward_years',a.get('years')),unit='每股',snapshot_hash=hashlib.sha256(json.dumps(snapshot,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest())
    def numeric(v):return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
    from backend.valuation_currency import currency_context
    price=s.get('price');shares=s.get('shares');aligned=currency_context(s, result)['price_comparable']
    def ratio(top,bottom):return top/bottom if numeric(top) and numeric(bottom) and bottom>0 else None
    cap=price*shares if numeric(price) and numeric(shares) and aligned else None
    bridge=s.get('equity_bridge_adjustment',0)
    ev=cap+s['net_debt']+bridge if cap is not None and numeric(s.get('net_debt')) and numeric(bridge) and bridge>=0 else None
    metrics={'PE':ratio(cap,s.get('net_income')),'PB':ratio(cap,s.get('equity')),'PS':ratio(cap,s.get('revenue')),'EV/EBITDA':ratio(ev,s.get('ebitda')),'EV/Sales':ratio(ev,s.get('revenue'))}
    if numeric(price) and aligned and numeric(s.get('ordinary_bvps')):metrics['PB']=ratio(price,s['ordinary_bvps'])
    for m in result.get('models',[]):
        model=m['model'];m['market_metric']={'value':metrics.get('PB' if model in ('PB-ROE','RIM') else model),'basis':'当前价格及所给财务口径计算；非自动保证TTM；缺失或币种不一致不计算','observed_at':s.get('as_of'),'financial_period':s.get('report_date')}
        m['benchmarks']={'industry':None,'historical':None,'note':'未接入完整行业/历史基准；可比样本工具另列实际名单、日期、口径与排除项，默认倍数不是行业平均'}
        m['sensitivity']=[]
        keys=MODEL_KEYS.get(model,([],[]))[1]
        route=(result['category'],[model])
        if m.get('status')=='ok':
            for key in keys:
                value=a.get(key)
                if not numeric(value) or key in ('years','forward_years'):continue
                rate=key in ('growth','terminal_growth','wacc','cost_equity','sustainable_roe','terminal_roe','earnings_growth','net_margin','market_share','holding_discount')
                step=.01 if rate else abs(value)*.01
                if not step:continue
                aa=copy.deepcopy(a);aa[key]=value+step
                try:
                    changed=calculate(s,aa,channel,locked_route=route)['models'][0]
                    m['sensitivity'].append({'parameter':key,'change':'+1个百分点' if rate else '+1%（相对变化）','before':value,'after':aa[key],'value':changed.get('value'),'delta':changed['value']-m['value'] if changed.get('status')=='ok' else None,'status':changed['status'],'note':'单变量重算，其他输入固定；非联合情景'})
                except (ValueError,OverflowError):m['sensitivity'].append({'parameter':key,'status':'超出适用域'})
        from upgrade.implied_expectations import solve
        m['reverse_valuation']=solve(model,s,a,channel,result['category'],calculate)
        m['limitations']=m.get('basis') or m.get('reason') or '依赖输入口径与研究假设；多模型不一定提供独立证据'
    def rounded(v):
        if isinstance(v,float): return round(v,8)
        if isinstance(v,list): return [rounded(x) for x in v]
        if isinstance(v,dict): return {k:rounded(x) for k,x in v.items()}
        return v
    for m in result.get('models',[]):
        for key in ('market_metric','sensitivity','reverse_valuation'):m[key]=rounded(m[key])
    return result
