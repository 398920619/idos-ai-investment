"""Read-only comparison for the reader, separate from the archived valuation."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re

TCL_REPORT = 'https://disc.static.szse.cn/download/disc/disk03/finalpage/2026-10-30/6278c1cf-8960-4e04-a5f5-dc78ecc695a9.PDF'
TCL_SHA256 = '577b3181ce36339ea0e2a0a99dfd69ca27fb332a6474f18dc04974c8d2f95698'


def _period(value):
    raw=re.sub('[^0-9]','',str(value or ''))[:8]
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError:
        return ''


def _unit(value):
    return format((value/Decimal('100000000')).quantize(Decimal('.01'),rounding=ROUND_HALF_UP),'f')


def _amount(value):
    if type(value) not in (int,float,str):
        return None
    try:
        result=Decimal(str(value))
    except ArithmeticError:
        return None
    return result if result.is_finite() and abs(result)<10**21 else None


def _annual(stock):
    end=_period(stock.get('report_date'))
    if not end.endswith('-12-31') or stock.get('market')!='A':
        return None
    history=stock.get('history')
    if not isinstance(history,list):return None
    year=int(end[:4])
    compare=[]
    for y in (year-1,year):
        rows=[r for r in history if isinstance(r,dict) and _period(r.get('report_date'))==f'{y}-12-31']
        if len(rows)!=1 or rows[0].get('currency')!='CNY':return None
        row=rows[0]
        ocf,capex=_amount(row.get('ocf')),_amount(row.get('capex'))
        if ocf is None or capex is None or capex<0:return None
        compare.append((str(y)+'年',ocf,capex))
    return compare,[], '保存快照中的连续两个财年，接口原值尚未逐项核对公告。'


def _hk(code,cutoff):
    # Use only the independently referenced, dated annual statements. Never
    # subtract the historical equity bridge or use a current stock price here.
    from hk_dcf_facts import POPMART,TENCENT
    from hk_historical_dcf import POPMART as pop_docs,TENCENT as tencent_docs
    ledger,docs,scale=(POPMART,pop_docs,1000) if code=='09992' else (TENCENT,tencent_docs,1000000)
    parts=['ppe_cash','intangible_cash']+(['land_cash'] if code=='00700' else [])
    compare=[];sources=[]
    for doc in sorted(docs,key=lambda d:d['year']):
        y=doc['year']
        if doc['published_at']>cutoff or y not in ledger:continue
        row=ledger[y]
        if not all(key in row for key in ['ocf',*parts]):return None
        compare.append((str(y)+'年',Decimal(row['ocf']['value'])*scale,
                        sum(Decimal(row[k]['value']) for k in parts)*scale))
        page=row['ocf']['page']
        sources.append({'label':f'{y} 年年报 · PDF 第 {page} 页','url':doc['url']+f'#page={page}'})
    if len(compare)<2 or int(compare[-1][0][:4])-int(compare[-2][0][:4])!=1:return None
    return compare[-2:],sources[-2:],'单独复算已核对的年报现金流量表。购建支出含设备和无形资产'+('及土地净付款' if code=='00700' else '')+'，未扣新增使用权资产。'


def review(report):
    company=report.get('company') or {}
    stock=(report.get('snapshot') or {}).get('stock') or {}
    code=company.get('code')
    cutoff=_period(report.get('created_at'))
    if not cutoff or not code or stock.get('code')!=code or stock.get('is_financial') or stock.get('data_source')=='sample':
        return None
    notes=[]
    if code=='002129' and cutoff>='2026-10-30':
        # Consolidated cash flows on p.17 in RMB; the comparative OCF is the
        # restated value on p.2. These statements do not amend the saved model.
        pair=[('2025年前三季度',Decimal('619864117.73'),Decimal('4483264066.91')),
              ('2026年前三季度',Decimal('430889009.77'),Decimal('3981428765.80'))]
        sources=[{'label':f'三季报 · PDF 第 {page} 页','url':TCL_REPORT+f'#page={page}'} for page in [17,2,8,9]]
        basis='另查深交所 2026 年 10 月 30 日三季报，按合并口径和上年调整后比较数复算。'
        notes=['光伏 · 公司披露硅片现金成本同比下降 17.3%。要判断利润能否改善，还要对照同规格成交价、单位毛利与回款。',
               '半导体 · 中环领先前三季度整体盈亏平衡，第三季度净利润 0.8 亿元。单季盈利能否延续，须跟踪高端产品订单、产能利用率与新增折旧。']
    else:
        result=_hk(code,cutoff) if code in ('00700','09992') else _annual(stock)
        if not result:return None
        pair,sources,basis=result
    previous,current=pair
    delta_in=current[1]-previous[1];delta_out=current[2]-previous[2]
    delta=delta_in-delta_out
    balance=current[1]-current[2];prior=previous[1]-previous[2]
    if balance<0 and prior<0:
        title='现金缺口'+('缩小' if delta>0 else '扩大' if delta<0 else '持平')
    elif balance>=0 and prior<0:title='经营现金流已覆盖购建支出'
    elif balance<0:title='经营现金流不再覆盖购建支出'
    else:title='现金结余'+('增加' if delta>0 else '下降' if delta<0 else '持平')
    if not delta:why='两项变动相抵，差额不变。'
    elif abs(delta_in)==abs(delta_out):why='经营现金流和购建支出变动的贡献相同。'
    elif abs(delta_in)>abs(delta_out):why='主要来自经营现金流'+('增加。' if delta_in>0 else '减少。')
    else:why='主要来自购建支出'+('减少。' if delta_out<0 else '增加。')
    rows=[]
    for key,a,b in [('经营现金净流入',previous[1],current[1]),('购建长期资产支出',previous[2],current[2]),('两项差额',prior,balance)]:
        rows.append(dict(label=key,before=_unit(a),now=_unit(b),change=_unit(b-a),raw=[str(a),str(b)]))
    def explain(name,amount):
        return name+(('增加' if amount>0 else '减少')+_unit(abs(amount))+' 亿元' if amount else '不变')
    lead=explain('经营现金净流入',delta_in)+'，'+explain('购建长期资产支出',delta_out)+'。'
    limit='两项差额只反映集团现金覆盖情况，不能直接归因于单项业务或当作估值用的 FCFF。'
    name=company.get('name') or code
    footer=basis+limit+(' 来源：'+' '.join(s['url'] for s in sources[:2]) if sources else '')
    return dict(title=title,why=why,lead=lead,previous=previous[0],current=current[0],rows=rows,
                document_sha256=TCL_SHA256 if notes else None,
                basis=basis,limit=limit,notes=notes,sources=sources,
                drafts={'雪球短评':f'{name} {current[0]}，{title}。与上年同期相比，{lead}{why}\n\n'+footer,
                        '公众号开头':f'{name}的钱花到哪里去了？\n\n对照{previous[0]}和{current[0]}，经营现金净流入减去购建长期资产支出，从 {_unit(prior)} 亿元变成 {_unit(balance)} 亿元。{title}，{why}\n\n{lead}下一步值得拆开看，回款、库存和投资节奏分别发生了什么变化？\n\n'+footer})
