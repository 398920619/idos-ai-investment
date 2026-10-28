"""SEC annual facts with matched periods and accession-level provenance."""
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import threading
import time
import requests

CACHE=Path(__file__).resolve().parents[1]/'upgrade/cache/sec'
LOCK=threading.Lock()
FIELDS={
 'revenue':['RevenueFromContractWithCustomerExcludingAssessedTax','Revenues','SalesRevenueNet'],
 'net_income_consolidated':['ProfitLoss','NetIncomeLoss'],
 'net_income':['NetIncomeLossAvailableToCommonStockholdersBasic'],
 'operating_ebit':['OperatingIncomeLoss'],
 'pretax_profit':['IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest','IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments'],
 'income_tax_expense':['IncomeTaxExpenseBenefit'],
 'interest_expense':['InterestExpenseNonoperating','InterestExpenseNonOperating','InterestExpense'],
 'depreciation_amortization':['DepreciationDepletionAndAmortization','DepreciationDepletionAndAmortizationPropertyPlantAndEquipment','DepreciationAmortizationAndAccretionNet'],
 'ocf':['NetCashProvidedByUsedInOperatingActivities'],
 'capex':['PaymentsToAcquirePropertyPlantAndEquipment','PaymentsToAcquireProductiveAssets'],
 'stock_compensation':['ShareBasedCompensation'],
 'equity':['StockholdersEquity'],
 'cash':['CashAndCashEquivalentsAtCarryingValue'],
 'finance_lease_additions':['RightOfUseAssetObtainedInExchangeForFinanceLeaseLiability'],
 'finance_lease_liability':['FinanceLeaseLiability'],
 'short_debt':['ShortTermBorrowings','CommercialPaper'],
 'long_debt_current':['LongTermDebtCurrent'],
 'long_debt_noncurrent':['LongTermDebtNoncurrent'],
 'debt_current':['DebtCurrent'],
 'finance_lease_principal':['FinanceLeasePrincipalPayments'],
 'interest_income':['InvestmentIncomeInterest'],
}
INSTANT_FIELDS={'equity','cash','finance_lease_liability','short_debt','debt_current','long_debt_current','long_debt_noncurrent'}


def download(url):
    CACHE.mkdir(parents=True,exist_ok=True)
    path=CACHE/(hashlib.sha256(url.encode()).hexdigest()+'.json')
    with LOCK:
        if path.exists() and time.time()-path.stat().st_mtime<86400:
            return json.loads(path.read_text(encoding='utf-8'))
        # A failed attempt is backed off too, without presenting stale facts as fresh.
        failure=path.with_suffix('.failed')
        if failure.exists() and time.time()-failure.stat().st_mtime<300:raise ValueError('SEC 暂不可用，五分钟后重试')
        try:
            time.sleep(.15)
            response=requests.get(url,headers={'User-Agent':os.getenv('SEC_USER_AGENT','IDOS personal research application'),'Accept-Encoding':'gzip, deflate'},timeout=18)
            response.raise_for_status()
            if len(response.content)>25000000:raise ValueError('SEC 文档超过读取上限')
            data=response.json();tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data),encoding='utf-8');tmp.replace(path)
            return data
        except Exception:
            failure.touch();raise


def company(code):
    code=code.upper()
    if not re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}',code):raise ValueError('美股代码无效')
    try:rows=download('https://www.sec.gov/files/company_tickers.json')
    except Exception:
        # Verified public identity hint; validate against SEC's company record.
        # Apple 2025 10-K: /Archives/edgar/data/320193/000032019325000079/
        hint={'MSFT':789019,'NVDA':1045810,'AAPL':320193}.get(code)
        if hint is None:raise
        record=download(f'https://data.sec.gov/submissions/CIK{hint:010d}.json')
        if code not in [str(t).upper() for t in record.get('tickers',[])]:raise ValueError('SEC 公司身份核验失败')
        return hint
    matches=[r for r in rows.values() if r.get('ticker','').upper()==code]
    if len(matches)!=1:raise ValueError('SEC 公司映射未唯一匹配')
    return int(matches[0]['cik_str'])


def pick(facts,tags,end,start=None,accession=None,unit='USD'):
    for tag in tags:
        rows=facts.get(tag,{}).get('units',{}).get(unit,[])
        rows=[r for r in rows if r.get('end')==end and r.get('form') in ('10-K','10-K/A')
              and (start is None and not r.get('start') or start is not None and r.get('start')==start)
              and (accession is None or r.get('accn')==accession)
              and isinstance(r.get('val'),(int,float)) and not isinstance(r.get('val'),bool) and math.isfinite(r['val'])]
        if rows:return tag,max(rows,key=lambda r:r.get('filed',''))
    return None,None


def normalize(payload,cik,*,accession=None,period_end=None,as_of=None):
    facts=payload.get('facts',{}).get('us-gaap',{})
    anchors=[]
    for r in facts.get('NetCashProvidedByUsedInOperatingActivities',{}).get('units',{}).get('USD',[]):
        try:days=(dt.date.fromisoformat(r['end'])-dt.date.fromisoformat(r['start'])).days
        except (KeyError,ValueError):continue
        if (r.get('form') in ('10-K','10-K/A') and 330<=days<=380
                and (accession is None or r.get('accn')==accession)
                and (period_end is None or r.get('end')==period_end)
                and (as_of is None or r.get('filed','9999')<=as_of)):
            anchors.append(r)
    if not anchors:raise ValueError('缺少可核验年度经营现金流期间')
    anchor=max(anchors,key=lambda r:(r['end'],r.get('filed','')))
    end,start,acc=anchor['end'],anchor['start'],anchor['accn']
    source=f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-", "")}/'
    out={'report_date':end,'period_start':start,'published_at':anchor.get('filed'),
         'report_year':'财年截止 '+end,'financial_currency':'USD','financial_units':'元','currency':'USD','market':'US',
         'cashflow_derivation_method':'us_cashflow_bridge','field_provenance':{},'sec_cik':cik,'sec_accession':acc}
    for field,tags in FIELDS.items():
        tag,row=pick(facts,tags,end,None if field in INSTANT_FIELDS else start,acc)
        if row is None:continue
        out[field]=row['val'];out['field_provenance'][field]={'source':source,'tag':tag,'unit':'USD','start':start if row.get('start') else None,'observation_period':end,'published_at':row.get('filed'),'accession':acc,'kind':'SEC_XBRL','value':row['val']}
    out['sec_note']='同一年度、同一申报的标准 XBRL 项目；自定义标签、租赁和非经常项仍需原文核验。'
    out['cashflow_input_gaps']=[{'field':key,'period':end,'source':source,'checked_tags':FIELDS[key],
        'reason':'同一申报、同一年度的标准 XBRL 未取得该项；未知不等于零，需核对当期原始披露。'}
        for key in ('interest_expense','finance_lease_additions','stock_compensation') if key not in out]
    tag,row=pick(facts,['CommonStockDividendsPerShareDeclared'],end,start,acc,'USD/shares')
    if row is not None:
        out['dps']=row['val']
        out['dps_currency']='USD'
        out['dividend_basis']='SEC 同财年宣告每股股利（USD/股）；不代表未来股利承诺'
        out['field_provenance']['dps']={'source':source,'tag':tag,'unit':'USD/shares','start':start,
            'observation_period':end,'published_at':row.get('filed'),'accession':acc,'kind':'SEC_XBRL','value':row['val']}
    tag,row=pick(facts,['CommonStockSharesOutstanding'],end,None,acc,'shares')
    if row is not None and row['val']>0:
        out['shares']=row['val'];out['shares_as_of']=end
        out['shares_source']='SEC 同申报财年末实际流通股数；不是加权平均股数'
        out['field_provenance']['shares']={'source':source,'tag':tag,'unit':'shares',
            'observation_period':end,'published_at':row.get('filed'),'accession':acc,'kind':'SEC_XBRL','value':row['val']}
    return debt_bridge(out)


def debt_bridge(stock):
    """Retain current debt aggregates without double-counting current maturities."""
    out=dict(stock);provenance=dict(out.get('field_provenance',{}))
    for key in ('net_debt','net_debt_ex_finance_leases','debt_bridge_components'):
        out.pop(key,None)
    def valid(k):return isinstance(out.get(k),(int,float)) and not isinstance(out[k],bool) and math.isfinite(out[k]) and out[k]>=0
    current=None;parts={}
    if valid('debt_current'):
        current=out['debt_current'];parts['debt_current']=current
    elif valid('short_debt') and valid('long_debt_current'):
        current=out['short_debt']+out['long_debt_current']
        parts.update(short_debt=out['short_debt'],long_debt_current=out['long_debt_current'])
    if current is not None and valid('long_debt_noncurrent') and valid('cash'):
        parts.update(long_debt_noncurrent=out['long_debt_noncurrent'],cash=out['cash'])
        from input_alignment import conflicts
        issues=conflicts(out,[*parts,'finance_lease_liability'])
        if issues:
            out['net_debt']=None
            out['net_debt_note']='债务明细口径冲突：'+'；'.join(issues)
            return out
        out['net_debt_ex_finance_leases']=current+out['long_debt_noncurrent']-out['cash']
        out['debt_bridge_components']=parts
        if valid('finance_lease_liability'):
            out['net_debt']=out['net_debt_ex_finance_leases']+out['finance_lease_liability']
            out['debt_bridge_components']['finance_lease_liability']=out['finance_lease_liability']
            out['net_debt_basis']='融资租赁资本化：全部流动债务+非流动长期债务+融资租赁负债−现金'
            provenance['net_debt']={'kind':'DERIVED_UNVERIFIED','source':'SEC 同期债务与现金项目推导','observation_period':out.get('report_date'),'formula':out['net_debt_basis']}
    out['field_provenance']=provenance
    return out


def supplement(stock,code):
    out=dict(stock or {})
    try:
        cik=company(code);sec=normalize(download(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json'),cik)
        # Do not splice a new filing into a different annual snapshot.
        old_end=out.get('report_date')
        if not old_end and out.get('history'):old_end=out['history'][0].get('report_date')
        if old_end and old_end!=sec['report_date']:
            out.setdefault('data_issues',[]).append('SEC 与接口报告期不同，未自动拼接：'+sec['report_date']);return out
        provenance=dict(out.get('field_provenance',{}))
        for key,value in sec.items():
            if key=='field_provenance':continue
            if key in FIELDS and out.get(key) is not None and out[key]!=value:
                out.setdefault('data_conflicts',[]).append({'field':key,'interface_value':out[key],'sec_value':value,'selected':'SEC 同期申报'})
            out[key]=value
        provenance.update(sec['field_provenance']);out['field_provenance']=provenance
        if out.get('ocf') is not None and out.get('capex') is not None:
            out['fcf']=out['ocf']-out['capex']
        out['cashflow_derivation_method']='us_cashflow_bridge'
        # Never retain an old provider aggregate whose lease coverage differs.
        out['net_debt']=None
        out=debt_bridge(out)
        if code.upper()=='AAPL':
            from sec_cashflow_evidence import supplement as supplement_original
            out=supplement_original(out)
        if code.upper()=='NVDA':
            from us_cashflow_materials import supplement_nvidia
            out=supplement_nvidia(out)
    except Exception as exc:out.setdefault('data_issues',[]).append('SEC 补齐失败：'+type(exc).__name__+'；保留现有来源，稍后可重试')
    return out


def documents(stock):
    import web_research
    cik=company(stock['code']);submission=download(f'https://data.sec.gov/submissions/CIK{cik:010d}.json')
    recent=submission.get('filings',{}).get('recent',{});docs=[];failures=[];attempted=0;seen_forms=set()
    try:
        url=f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json'
        facts=normalize(download(url),cik)
        body=json.dumps({'report_date':facts['report_date'],'currency':'USD','fields':facts['field_provenance']},ensure_ascii=False)
        dates=[v.get('published_at','') for v in facts['field_provenance'].values()]
        docs.append({'url':url,'title':stock['code']+' SEC 年度结构化财务披露','text':body,
            'published_at':max(dates) if dates else None,'kind':'SEC XBRL 标准财务项目；不包含完整管理层讨论，不能证明定性竞争判断',
            'content_hash':hashlib.sha256(body.encode()).hexdigest()})
    except Exception as exc:failures.append({'source':'SEC XBRL','reason':type(exc).__name__})
    for i,form in enumerate(recent.get('form',[])):
        if form not in ('10-K','10-Q') or form in seen_forms:continue
        seen_forms.add(form)
        acc=recent['accessionNumber'][i];filename=recent['primaryDocument'][i]
        if not re.fullmatch(r'[\w.-]+',filename):continue
        url=f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-", "")}/{filename}'
        attempted+=1
        try:page=web_research.read_page(url)
        except Exception as exc:
            failures.append({'source':url,'reason':type(exc).__name__+'：正文未读取，不能当作证据'})
            if attempted>=2:break
            continue
        docs.append({**page,'title':stock['code']+' '+form,'published_at':recent['filingDate'][i],'kind':'SEC 原始披露正文摘录，非全文核验','content_hash':hashlib.sha256(page['text'].encode()).hexdigest()})
        if attempted>=2:break
    return {'documents':docs,'failures':failures}
