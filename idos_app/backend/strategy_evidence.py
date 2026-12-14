"""Reconcile clearly labelled segment rows from saved Chinese disclosures.

Extracted rows are leads for a W review, never approved premises. Keep document
identity, statement period and the continuous excerpt together for inspection.
"""
import re
from datetime import date
from decimal import Decimal

HEADER = re.compile(
    r'营业收入\s+营业成本\s+毛利率\s+营业收入比上年同期增减\s+'
    r'营业成本比上年同期增减\s+毛利率比上年同期增减'
)
AMOUNT = r'(?:\d{1,3}(?:,\d{3})+|\d{1,18})\.\d{2}'
PCT = r'[+-]?\d{1,5}\.\d{2}%'
ROW = re.compile(
    rf'(?P<product>[^\s,，%]{{2,28}})\s+(?P<revenue>{AMOUNT})\s+(?P<cost>{AMOUNT})\s+'
    rf'(?P<margin>{PCT})\s+{PCT}\s+{PCT}\s+(?P<delta>{PCT})'
)


def product_tables(page_text):
    """Only parse complete rows. Do not repair split digits or infer a missing header."""
    for header in HEADER.finditer(page_text):
        body = page_text[header.end():header.start()+700]
        start = re.search(r'(?m)^分产品[ \t]*$', body)
        if not start:
            continue
        rows = []
        end = header.end() + start.end()
        for line in body[start.end():].splitlines(keepends=True):
            if not line.endswith(('\r','\n')) and end + len(line) < len(page_text):
                break
            if not line.strip():
                end += len(line)
                continue
            m = ROW.fullmatch(line.strip())
            if not m:
                break
            revenue, cost = (Decimal(m[k].replace(',','')) for k in ('revenue','cost'))
            margin, delta = (Decimal(m[k][:-1]) for k in ('margin','delta'))
            if revenue <= 0 or abs((revenue-cost)*100/revenue - margin) > Decimal('0.005'):
                break
            rows.append({'product':m['product'],'revenue':m['revenue'],'cost':m['cost'],
                         'margin':float(margin),'change_pp':float(delta)})
            end += len(line)
        if rows and any(r['margin'] < 0 or r['change_pp'] < 0 for r in rows):
            yield {'quote':page_text[header.start():end].strip(),'rows':rows}


def margin_lead(report):
    """Use only the exact report snapshot, regardless of later local downloads."""
    company = report.get('company') or {}
    if not company.get('code'):
        return None
    try:
        cutoff = date.fromisoformat(str(report.get('created_at'))[:10])
    except ValueError:
        return None
    docs = (report.get('collection') or {}).get('documents') or []
    leads = []
    for doc in docs:
        if (doc.get('issuer_code') != company['code'] or not doc.get('id')
                or not doc.get('title') or doc.get('metadata_only')
                or not str(doc.get('url') or '').startswith('https://')
                or doc.get('report_type') not in ('半年度','年度','年报','半年报')):
            continue
        try:
            published = date.fromisoformat(str(doc.get('published_at'))[:10])
            period = date.fromisoformat(str(doc.get('reporting_period')))
        except ValueError:
            continue
        if not period <= published <= cutoff:
            continue
        pages = re.split(r'\[PDF页 (\d+)\]',str(doc.get('text') or ''))
        for page,text in zip(pages[1::2],pages[2::2]):
            for table in product_tables(text):
                leads.append({**table,'document_id':doc['id'],'title':doc['title'],'url':doc['url'],
                              'page':int(page),'as_of':published.isoformat(),'period':period.isoformat(),
                              'status':'review_lead','note':'按（营业收入 − 营业成本）÷ 营业收入核对本期毛利率，同比变化取自表内最后一列。负毛利与毛利率下降须分开看。还需对照同业价格、销量及单位成本，才能区分行业压力和公司自身约束。'})
    if leads:
        return max(leads,key=lambda v:(v['period'],v['as_of']))
