"""Narrow official FCF reconciliation; never substitute an unknown item with zero."""
import re
import time
from pathlib import Path
from bs4 import BeautifulSoup
import web_research

URL='https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-Fourth-Quarter-and-Fiscal-2026/'
CACHE=Path(__file__).resolve().parents[1]/'upgrade/cache/nvda-fy2026-fcf.html'


def reconcile(raw, stock):
    if stock.get('report_date') != '2026-01-25':
        raise ValueError('尚无该财年设备还本的原文解析规则')
    soup=BeautifulSoup(raw,'html.parser')
    tables=[t for t in soup.find_all('table') if 'Free cash flow' in t.get_text()]
    labels={'ocf':'GAAP net cash provided by operating activities',
            'capex':'Purchases related to property and equipment and intangible assets',
            'equipment_principal':'Principal payments on property and equipment and intangible assets',
            'company_fcf':'Free cash flow'}
    for table in tables:
        text=table.get_text(' ',strip=True)
        if not all(x in text for x in ('Twelve Months Ended','January 25,','2026','In millions')):
            continue
        values={}
        for key,label in labels.items():
            rows=[r for r in table.find_all('tr') if r.get_text(' ',strip=True).startswith(label)]
            if len(rows)!=1:break
            suffix=rows[0].get_text(' ',strip=True)[len(label):]
            numbers=re.findall(r'\d[\d,]*(?:\.\d+)?',suffix)
            if len(numbers)!=5:break  # three quarterly columns followed by two annual columns
            values[key]=float(numbers[3].replace(',',''))*1e6
        if len(values)!=4:continue
        if any(stock.get(k) != values[k] for k in ('ocf','capex')):
            raise ValueError('官方FCF表与同年SEC现金流不一致，未采用')
        if values['ocf']-values['capex']-values['equipment_principal'] != values['company_fcf']:
            raise ValueError('官方FCF对账不平，未采用')
        return values
    raise ValueError('官方FCF表结构或列数未核验，未采用')


def supplement_nvidia(stock, as_of=None):
    out=dict(stock)
    # Restricted mapping cannot silently reuse FY2026 amounts in another vintage.
    if stock.get('report_date')!='2026-01-25' or (as_of and as_of<'2026-02-25'):
        out.setdefault('data_issues',[]).append('该历史年度设备融资还本尚待原文核验；不使用最新金额回填')
        return out
    try:
        cached=CACHE.exists() and time.time()-CACHE.stat().st_mtime<86400
        if cached:
            raw=CACHE.read_bytes()
        else:
            _,_,raw=web_research.retrieve(URL,limit=3000000)
        values=reconcile(raw,stock)
        if not cached:
            CACHE.parent.mkdir(parents=True,exist_ok=True)
            CACHE.write_bytes(raw)
        out.update(values)
        out['fcf']=values['company_fcf']
        out['company_fcf_reconciliation']={'source':URL,'period':'2026-01-25',
            'formula':'经营现金流−现金资本支出−设备及无形资产还本','values':values,
            'cache_reused':cached,'cache_fetched_at_unix':CACHE.stat().st_mtime}
        # Cash repayment convention is an explicit approximation, not capitalized-lease FCFF.
        if out.get('net_debt_ex_finance_leases') is not None:
            out['cashflow_derivation_method']='us_equipment_cash_basis'
            out['net_debt']=out['net_debt_ex_finance_leases']
            out['net_debt_basis']='设备融资按还本现金成本处理；净债务不含设备融资负债，属于研究近似'
            out['net_debt_note']=out['net_debt_basis']
            out['field_provenance']=dict(out.get('field_provenance',{}))
            for field in ('fcf','net_debt'):
                out['field_provenance'][field]={'source':URL,'observation_period':out['report_date'],
                    'kind':'DERIVED_UNVERIFIED','formula':out['net_debt_basis'] if field=='net_debt' else '公司FCF表对账：OCF−资本支出−设备及无形资产还本'}
    except Exception as exc:
        out.setdefault('data_issues',[]).append('公司FCF原文对账未完成：'+type(exc).__name__)
    return out
