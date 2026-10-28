"""Verify missing cash-flow inputs against the exact original annual filing.

Only exact standard concepts in a consolidated, same-year USD context qualify.
Company extensions, net amounts and lease balances are evidence of different
concepts, never aliases for missing interest expense or finance-lease additions.
"""
import hashlib
import datetime as dt
import math
import os
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

TAGS = {
    'interest_expense': ('InterestExpenseNonoperating', 'InterestExpenseNonOperating', 'InterestExpense'),
    'finance_lease_additions': ('RightOfUseAssetObtainedInExchangeForFinanceLeaseLiability',),
}
CACHE = Path(__file__).resolve().parents[1] / 'upgrade/cache/sec-original'


def inspect_filing(raw, stock, source):
    days = (dt.date.fromisoformat(stock['report_date'])-dt.date.fromisoformat(stock['period_start'])).days
    if not 330 <= days <= 380:raise ValueError('不是完整财年')
    cik = str(int(stock['sec_cik']))
    accession = stock['sec_accession']
    prefix = f'https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace("-", "")}/'
    if not source.startswith(prefix) or not re.fullmatch(r'[\w.-]+\.htm[l]?', source[len(prefix):]):
        raise ValueError('原文不属于同一 SEC 申报')
    soup = BeautifulSoup(raw, 'html.parser')
    namespaces = soup.html.attrs if soup.html else {}
    if not re.fullmatch(r'https?://fasb.org/us-gaap/\d{4}', namespaces.get('xmlns:us-gaap', '')):
        raise ValueError('未核验 US GAAP 标签命名空间')
    def text(tag, name):
        child = tag.find(name)
        return child.get_text(strip=True) if child else None
    forms = {t.get_text(strip=True) for t in soup.find_all('ix:nonnumeric', attrs={'name':'dei:DocumentType'})}
    if forms != {'10-K'} and forms != {'10-K/A'}:
        raise ValueError('原文不是可识别的年度申报')
    contexts = set()
    for context in soup.find_all('xbrli:context'):
        if context.find(['xbrli:segment', 'xbrli:scenario', 'xbrldi:explicitmember', 'xbrldi:typedmember']):
            continue
        identity = text(context, 'xbrli:identifier')
        if (identity and identity.lstrip('0') == cik and
                text(context, 'xbrli:startdate') == stock['period_start'] and
                text(context, 'xbrli:enddate') == stock['report_date']):
            contexts.add(context.get('id'))
    units = {u.get('id') for u in soup.find_all('xbrli:unit')
             if not u.find('xbrli:divide') and len(u.find_all('xbrli:measure')) == 1
             and text(u, 'xbrli:measure') == 'iso4217:USD'}
    if not contexts or stock.get('financial_currency') != 'USD':
        raise ValueError('公司、完整年度或币种不匹配')
    def values(names):
        found = []
        for fact in soup.find_all('ix:nonfraction'):
            if fact.get('name') not in names or fact.get('contextref') not in contexts or fact.get('unitref') not in units:
                continue
            if fact.get('xsi:nil') in ('true', '1') or fact.get('continuedat'):
                continue
            fmt = fact.get('format', '').split(':')[-1]
            if fmt not in ('', 'num-dot-decimal', 'numdotdecimal', 'fixed-zero', 'zerodash'):
                continue
            number = fact.get_text(strip=True).replace(',', '').replace('\u00a0', '')
            if fmt in ('fixed-zero', 'zerodash'):
                if number not in ('-', '—', '–', '0'):continue
                number = '0'
            if not re.fullmatch(r'\d+(?:\.\d+)?', number):continue
            try:
                scale = int(fact.get('scale', '0'))
                if abs(scale) > 12:continue
                value = float(number) * 10**scale * (-1 if fact.get('sign') == '-' else 1)
            except (ValueError, OverflowError):continue
            if math.isfinite(value):found.append((fact['name'], value))
        return found
    # Corroborate companyfacts and the original before accepting any supplement.
    anchor = values({'us-gaap:NetCashProvidedByUsedInOperatingActivities'})
    if not anchor or {v for _, v in anchor} != {stock.get('ocf')}:
        raise ValueError('原文年度经营现金流与当前快照不一致')
    fields = {}
    for key, tags in TAGS.items():
        rows = values({'us-gaap:' + tag for tag in tags})
        amounts = {v for _, v in rows}
        matched = len(amounts) == 1 and next(iter(amounts)) >= 0
        fields[key] = {'status':'matched' if matched else 'conflict' if len(amounts)>1 else 'not_found',
                       'checked_tags':list(tags)}
        if matched:fields[key].update(value=rows[0][1], tag=rows[0][0])
    return {'source':source, 'period':stock['report_date'], 'period_start':stock['period_start'],
            'accession':accession, 'content_hash':hashlib.sha256(raw).hexdigest(), 'fields':fields}


def read_original(url):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / (hashlib.sha256(url.encode()).hexdigest()+'.html')
    if path.exists() and time.time()-path.stat().st_mtime < 86400:
        return path.read_bytes(), path.stat().st_mtime
    failure = path.with_suffix('.failed')
    if failure.exists() and time.time()-failure.stat().st_mtime < 300:
        raise ValueError('SEC 原文读取稍后重试')
    try:
        with requests.get(url, headers={'User-Agent':os.getenv('SEC_USER_AGENT', 'IDOS/1.0 (personal research; annual filing verification)')},
                          timeout=18, stream=True) as response:
            response.raise_for_status()
            if response.url != url:raise ValueError('原始申报地址发生跳转')
            chunks=[];size=0
            for chunk in response.iter_content(65536):
                size+=len(chunk)
                if size>5000000:raise ValueError('原始申报超过读取上限')
                chunks.append(chunk)
            raw=b''.join(chunks)
        # The cache is transport-only; every use repeats semantic validation.
        path.write_bytes(raw)
        return raw, path.stat().st_mtime
    except Exception:
        failure.touch()
        raise


def supplement(stock):
    from us_disclosures import download
    missing = [k for k in TAGS if stock.get(k) is None]
    if not missing:return stock
    out = dict(stock)
    out['field_provenance'] = dict(stock.get('field_provenance', {}))
    gaps = {g['field']:dict(g) for g in stock.get('cashflow_input_gaps', [])}
    try:
        cik = int(stock['sec_cik'])
        recent = download(f'https://data.sec.gov/submissions/CIK{cik:010d}.json')['filings']['recent']
        index = recent['accessionNumber'].index(stock['sec_accession'])
        filename = recent['primaryDocument'][index]
        if recent['form'][index] not in ('10-K', '10-K/A') or not re.fullmatch(r'[\w.-]+\.htm[l]?', filename):
            raise ValueError('申报文件信息未通过校验')
        source = f'https://www.sec.gov/Archives/edgar/data/{cik}/{stock["sec_accession"].replace("-", "")}/{filename}'
        raw, fetched = read_original(source)
        audit = inspect_filing(raw, stock, source)
        audit['fetched_at_unix'] = fetched
        out['cashflow_source_audit'] = audit
        for key in missing:
            row = audit['fields'][key]
            if row['status'] == 'matched':
                out[key] = row['value']
                out['field_provenance'][key] = {'kind':'SEC_INLINE_XBRL', 'source':source,
                    'tag':row['tag'], 'unit':'USD', 'start':stock['period_start'],
                    'observation_period':stock['report_date'], 'accession':stock['sec_accession'],
                    'value':row['value'], 'content_hash':audit['content_hash']}
                gaps.pop(key, None)
            elif key in gaps:
                gaps[key].update(source=source, original_checked=True,
                    reason='已核对同公司、同财年的 SEC 原始申报标签，'+
                    ('发现数值冲突，未采用。' if row['status']=='conflict' else '仍未取得可直接采用的独立金额。')+
                    ('其他收支净额、未来利息及利率敏感性金额均不能替代当期费用化利息。' if key=='interest_expense' else
                     '全部租赁新增额、融资租赁期末余额或余额差额均不能替代当期新增融资租赁资产。'))
    except Exception as exc:
        out['cashflow_source_audit'] = {'status':'unavailable', 'period':stock.get('report_date'),
            'reason':'原始申报核验未完成：'+type(exc).__name__+'；未填入任何推测值，可稍后重试。'}
    out['cashflow_input_gaps'] = list(gaps.values())
    return out
