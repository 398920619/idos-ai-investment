"""Research source age and deterministic disclosure-to-claim review."""
import re
from datetime import date, datetime, timedelta, timezone

PREFERRED = 180
SUPPLEMENT = 365
TIERS = {'preferred':'优先 · 180天内', 'supplement':'补充 · 181–365天',
         'historical':'历史资料 · 超过365天', 'unknown':'日期待核验', 'future':'晚于报告截止日'}


def day(value):
    raw = str(value or '').strip().replace('/', '-')
    try:
        if re.fullmatch(r'\d{8}(?:\d{6})?', raw):
            return datetime.strptime(raw[:8], '%Y%m%d').date()
        if 'T' in raw and ('+' in raw[10:] or '-' in raw[10:] or raw.endswith('Z')):
            return datetime.fromisoformat(raw.replace('Z', '+00:00')).astimezone(timezone(timedelta(hours=8))).date()
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def cutoff(report):
    company = report.get('company') or {}
    values = [day(company.get('as_of')), day(report.get('created_at'))]
    return min((d for d in values if d), default=date.today())


def recency(published, at):
    stamp = day(published)
    if not stamp:
        return 'unknown'
    age = (at - stamp).days
    if age < 0:
        return 'future'
    if age <= PREFERRED:
        return 'preferred'
    return 'supplement' if age <= SUPPLEMENT else 'historical'


def is_research(document):
    kind = str(document.get('kind') or '')
    return any(term in kind for term in ('券商研报', '券商研究', '机构研报', '提交研报')) or bool(document.get('research_scope'))


def for_current_claims(collection, at):
    """Preserve the archive. Limit material passed into contemporary research."""
    archive = []
    for doc in collection.get('documents', []):
        stamp = doc.get('published_at')
        tier = recency(stamp, at)
        if tier == 'future':
            continue
        if is_research(doc) and tier not in ('preferred', 'supplement'):
            continue
        archive.append(doc)
    rank = {'preferred':0,'supplement':1,'historical':2,'unknown':3}
    archive.sort(key=lambda d: (bool(d.get('metadata_only')), is_research(d),
                               rank[recency(d.get('published_at'), at)]))
    return {**collection, 'documents': archive, 'research_cutoff': at.isoformat()}


def source_status(document, at, observation_period=None):
    if not is_research(document):
        return {}
    tier = recency(document.get('published_at'), at)
    return {'freshness':tier, 'freshness_label': TIERS[tier],
            'observation_period': observation_period or document.get('observation_period')}


HKEX_POP_INDEX = 'https://www1.hkexnews.hk/search/titlesearch.xhtml?category=0&market=SEHK&stockId=1000068054'
EVENTS = (
    ('经营与业绩', r'results announcement|quarterly results|business update|profit (alert|warning)|10-[KQ]|20-F|业绩|業績|经营|經營|三季报|半年报|年报|定期报告',
     ('core','business','competition','finance','valuation','risk')),
    ('资本配置', r'share buyback|repurchase|dividend|share placing|回购|回購|配股|派息',
     ('management','finance','valuation')),
    ('治理变动', r'(appointment|resignation) of .*director|董事变更|董事變更|董事辭任',
     ('management','risk')),
    ('监管与法律', r'regulatory|litigation|investigation|处罚|處罰|诉讼|訴訟',
     ('policy','risk')),
)


def _pop_announcements(html, source):
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin, urlsplit
    rows = []
    for row in BeautifulSoup(html, 'html.parser').select('tr'):
        content = row.get_text(' ', strip=True)
        stamp = re.search(r'\b\d{2}/\d{2}/\d{4}\b', content)
        if not stamp or not re.search(r'\b09992\b', content):
            continue
        link = next((a for a in row.select('a[href]') if '.pdf' in a['href'].lower()), None)
        if link is None:
            continue
        url = urljoin(source, link['href'])
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.hostname not in ('www.hkexnews.hk', 'www1.hkexnews.hk'):
            continue
        published = datetime.strptime(stamp.group(), '%d/%m/%Y').date().isoformat()
        title = link.get_text(' ', strip=True)
        rows.append(dict(published_at=published,title=title,url=url))
    if not rows:
        raise ValueError('港交所目录未返回可识别的泡泡玛特公告')
    return rows


def announcements(code):
    from research_data import POP_Q3, POP_H1, search
    records = []
    if code == '09992':
        for title, stamp, url in [('泡泡玛特第三季度经营更新', '2026-10-27', POP_Q3),
                                  ('泡泡玛特中期业绩', '2026-08-20', POP_H1)]:
            records.append(dict(title=title, published_at=stamp, url=url))
        latest = search(series='top_yoy')
        if latest:
            row = latest[-1]
            records.append({'title':'同行 TOP TOY 季度业绩更新', 'url':row['source'],
                            'published_at':row['published_at'],'peer':True})
        from web_research import retrieve
        try:
            final, _, payload = retrieve(HKEX_POP_INDEX, limit=3_000_000)
            records.extend(_pop_announcements(payload, final))
            return records, '港交所披露易首屏及已核对公开公告'
        except (OSError, ValueError, RuntimeError) as exc:
            return records, '港交所目录本次未取得，以下为已核对公开公告 · '+type(exc).__name__
    if re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}', code):
        from us_disclosures import company, download
        from requests import RequestException
        try:
            cik = company(code)
            recent = download(f'https://data.sec.gov/submissions/CIK{cik:010d}.json')['filings']['recent']
            fields = ('form','accessionNumber','primaryDocument','filingDate')
            for form, accession, filename, stamp in zip(*(recent[field][:100] for field in fields)):
                if form in ('10-K','10-Q','10-K/A','10-Q/A','20-F','20-F/A') and re.fullmatch(r'[\w.-]+',filename):
                    url = f'https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace("-", "")}/{filename}'
                    records.append({'title':f'{code} SEC {form}', 'url':url, 'published_at':stamp})
            return records, 'SEC 最近100条披露中的定期报告'
        except (ValueError, OSError, KeyError, RequestException) as exc:
            return records, 'SEC 目录本次未取得 · '+type(exc).__name__
    from filing_updates import discover
    found = discover(code)
    status = '公告目录已检查' if found['status'] == 'checked' else '公告覆盖不完整'
    return found['records'], status+' · '+found['scope']


def affected(report, chapters, releases):
    from research_data import publisher_key
    at = cutoff(report)
    proposals = []
    seen = set()
    for release in sorted(releases, key=lambda r: str(r.get('published_at') or ''), reverse=True):
        published = day(release.get('published_at'))
        source = str(release.get('url') or '')
        title = release.get('title') or ''
        category = next(((label, chapters) for label, pattern, chapters in EVENTS if re.search(pattern, title, re.I)), None)
        if not published or published <= at or published > date.today() or not source.startswith('https://') or not category:
            continue
        label, keys = category
        if release.get('peer'):
            keys = ('competition','risk')
        # Avoid listing multiple routine buyback returns above a substantive release.
        identity = label if label == '资本配置' else publisher_key(source)
        if identity in seen:
            continue
        seen.add(identity)
        items = []
        for chapter in chapters:
            if chapter['key'] not in keys:
                continue
            older_claims = []
            for item in chapter.get('items', []):
                linked = item.get('source_details') or []
                if any(publisher_key(ref.get('url')) == publisher_key(source) for ref in linked):
                    continue
                if any((day(ref.get('published_at')) or date.min) >= published for ref in linked):
                    continue
                if item.get('claim'):
                    older_claims.append(item['claim'])
            if older_claims:
                items.append({'chapter':chapter['title'], 'claims':older_claims[:2]})
        panorama = report.get('industry_panorama') or {}
        trend_sources = {publisher_key(r['source']) for rows in (panorama.get('trends') or {}).values() for r in rows}
        includes_trend = publisher_key(source) in trend_sources
        if not includes_trend and (release.get('peer') or label == '经营与业绩'):
            current = next((r['summary'] for r in panorama.get('rows', []) if r['key'] == 'cycle'), '')
            items.append({'chapter':'行业全景图 · 短期景气', 'claims':[current or '公司及同行近期经营趋势']})
        if items:
            proposals.append({'title':title,'source':source, 'published_at':published.isoformat(), 'category':label, 'affected':items})
        if len(proposals) >= 8:
            break
    return proposals
