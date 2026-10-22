"""Long-only, cash-funded incremental allocation under shared stress scenarios."""
import math

def n(v,name,lo=0,hi=1):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError(name+'无效')
    return float(v)

def calculate(p):
    capital=n(p.get('capital'),'总资产',1,1e16)
    if not p.get('currency') or not p.get('horizon') or not p.get('basis'):raise ValueError('币种、持有期、压力依据必填')
    holdings=p.get('holdings',[]); scenarios=p.get('scenarios',[]); target=p.get('target',{})
    if not isinstance(holdings,list) or len(holdings)>100 or not isinstance(scenarios,list) or not 1<=len(scenarios)<=30:raise ValueError('持仓最多100项，共同情景1–30项')
    cash=n(p.get('cash_weight'),'现金权重');reserve=n(p.get('cash_reserve'),'保留现金')
    budget=n(p.get('loss_budget'),'组合损失预算')
    codes=set();total=0
    for row in holdings:
        code=row.get('code')
        if not code or code in codes or not row.get('sector') or not row.get('country'):raise ValueError('持仓代码唯一，行业和国家必填')
        codes.add(code);total+=n(row.get('weight'),'持仓权重')
    if abs(total+cash-1)>1e-6:raise ValueError('现有持仓与现金权重合计必须为100%')
    if not target.get('code') or not target.get('sector') or not target.get('country'):raise ValueError('目标股票代码、行业、国家必填')
    if any(r['code']==target['code'] and (r['sector']!=target['sector'] or r['country']!=target['country']) for r in holdings):
        raise ValueError('同一股票的行业与国家必须一致，不能通过重新分类绕过集中度约束')
    existing=sum(r['weight'] for r in holdings if r['code']==target['code'])
    funding=p.get('funding_code')
    sold=next((r for r in holdings if r['code']==funding),None) if funding else None
    if funding and (sold is None or funding==target['code']):raise ValueError('换仓来源必须是已有的另一只股票')
    limits={'现金约束':cash-reserve,'单公司上限':n(p.get('company_cap'),'公司上限')-existing,
        '行业上限':n(p.get('sector_cap'),'行业上限')-sum(r['weight'] for r in holdings if r['sector']==target['sector']),
        '国家上限':n(p.get('country_cap'),'国家上限')-sum(r['weight'] for r in holdings if r['country']==target['country']),
        '流动性新增上限':n(p.get('liquidity_cap'),'流动性上限')}
    if sold:
        limits['现金约束']=1 if cash>=reserve else cash-reserve
        limits['可卖出来源持仓']=sold['weight']
        for label,key in [('行业上限','sector'),('国家上限','country')]:
            if sold[key]==target[key] and limits[label]>=0:limits[label]=1
    details=[];names=set()
    for s in scenarios:
        if not s.get('name') or s['name'] in names or not s.get('source'):raise ValueError('情景名称唯一且依据必填')
        names.add(s['name']);losses=s.get('losses',{})
        if not isinstance(losses,dict) or not codes.issubset(losses):raise ValueError('每个共同情景必须覆盖全部持仓')
        base=sum(r['weight']*n(losses[r['code']],'压力损失',-1,1) for r in holdings)
        downside=n(s.get('target_loss'),'目标压力跌幅',.000001,1)
        if target['code'] in losses and abs(n(losses[target['code']],'目标已有持仓损失',-1,1)-downside)>1e-9:
            raise ValueError('同一情景下目标股票的已有持仓和新增仓位必须使用相同损失率')
        source_loss=n(losses[funding],'换出股票损失',-1,1) if sold else 0
        marginal=downside-source_loss
        remaining=budget-base
        limits['压力：'+s['name']]=remaining/marginal if marginal>0 else (1 if remaining>=0 else -1)
        details.append({'name':s['name'],'existing_loss':base,'budget':budget,'remaining_budget':remaining,'target_loss':downside,'funding_loss':source_loss,'marginal_loss':marginal,'source':s['source']})
    feasible=all(v>=-1e-9 for v in limits.values()); upper=max(0,min(limits.values())) if feasible else 0
    for d in details:d['loss_after_addition']=d['existing_loss']+upper*d['marginal_loss']
    sensitivity_limits=[v for k,v in limits.items() if not k.startswith('压力：')]
    for d in details:
        marginal=min(1,d['target_loss']*1.5)-d['funding_loss']
        sensitivity_limits.append(d['remaining_budget']/marginal if marginal>0 else 1)
    return {'status':'feasible' if feasible else 'existing_breach','additional_weight_range':[0,upper], 'total_target_weight_range':[existing,existing+upper], 'additional_amount_upper':upper*capital,'currency':p['currency'],'binding_constraints':[k for k,v in limits.items() if v<=upper+1e-9],'limits':limits,'scenarios':details,'input':p,'sensitivity':{'target_losses_up_50pct_upper':max(0,min(sensitivity_limits)) if feasible else 0},'funding_code':funding,'formula':'情景损失变化=新增权重×(目标损失率−换出资产损失率)；现金损失率按0处理','note':'仅计算现金加仓或等金额换仓的可行上限，不是最优仓位或买入建议；已有超限须先复核。共同情景包括汇率、费用和跳空的假设应由用户纳入。没有概率校准，不计算CVaR；不保证最大回撤。'}
