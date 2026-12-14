"""Public observations with source identity, scope and availability dates."""
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit

import local_store

CHECKED = '2026-11-23'
RESEARCH_TIMEZONE = timezone(timedelta(hours=8))
TOP_DRAFT = 'https://www.hkexnews.hk/app/sehk/2026/108384/a131512/sehk26033103600_c.pdf#page=7'
KPMG = 'https://assets.kpmg.com/content/dam/kpmgsites/cn/pdf/zh/2026/04/panoramic-insights-and-trend-prospects-of-the-tide-play.pdf.coredownload.inline.pdf'
TOY_CTA = 'https://www.toy-cta.org/detail?id=37582'
POP_H1 = 'https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0820/2026082000353.pdf#page=24'
POP_Q1 = 'https://www.hkexnews.hk/listedco/listconews/sehk/2026/0512/2026051200580_c.pdf#page=1'
POP_Q3 = 'https://www1.hkexnews.hk/listedco/listconews/sehk/2026/1027/2026102700268.pdf#page=1'
MINISO_IR = 'https://ir.miniso.com/'
BLS_OCT = 'https://www.bls.gov/news.release/archives/cpi_11102026.htm'

KINDS = {'reported': '披露值', 'historical_estimate': '机构历史估算', 'forecast': '原报告预测',
         'derived': '由原始值计算', 'missing': '官方未发布'}


def _point(series, name, period, value, unit, scope, kind, provider, published_at,
           source, locator, basis, *, low=None, high=None, formula=None, keywords='', available_at=None):
    row = dict(series=series, name=name, period=str(period), value=value, low=low,
               high=high, unit=unit, scope=scope, kind=kind, kind_label=KINDS[kind],
               provider=provider, published_at=published_at, available_at=available_at or published_at,
               checked_at=CHECKED, source=source, locator=locator, basis=basis,
               formula=formula, keywords=keywords)
    encoded = json.dumps(row, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    row['id'] = hashlib.sha256(encoded).hexdigest()[:24]
    return row


def _seed():
    rows = []
    for year, value in enumerate([249, 345, 352, 430, 587, 875, 1264, 1719, 2243, 2770, 3310], 2020):
        rows.append(_point('toy_frost', '中国潮玩零售额 · TOP TOY 申请稿', year, value, '亿元人民币', '中国潮玩终端零售',
            'historical_estimate' if year <= 2025 else 'forecast', '弗若斯特沙利文（TOP TOY 委托）',
            '2026-03-31', TOP_DRAFT, 'PDF 第7页 / 印刷第96页，总计',
            '手办、3D拼装模型、搪胶毛绒及其他潮玩，按终端零售额统计。取原图总计，十亿元 × 10 转为亿元。'))
    rows.append(_point('toy_cta', '中国潮玩零售额 · 中国玩协', 2025, 676.9, '亿元人民币',
        '国内潮流和收藏玩具零售', 'historical_estimate', '中国玩具和婴童用品协会',
        '2026-03-26', TOY_CTA, '白皮书发布摘要第二节', '行业调研与平台数据。品类、渠道覆盖和统计方法按协会口径。'))
    for year, value in [(2024, 587), (2025, 825), (2030, 2133)]:
        page = 3 if year == 2030 else 9
        rows.append(_point('toy_kpmg', '中国潮玩零售额 · 毕马威报告', year, value, '亿元人民币', '中国潮玩市场',
            'historical_estimate' if year == 2024 else 'forecast', '毕马威（引述弗若斯特沙利文）',
            '2026-04', KPMG+'#page='+str(page), 'PDF 第'+str(page)+'页',
            '原文仅标2026年4月，证据可见日保守取月末。保留原报告预测标签及其原始口径。',
            available_at='2026-04-30'))
    for quarter, published, source, low, high in [('2026Q1','2026-05-12',POP_Q1,75,80),
                                                  ('2026Q3','2026-10-27',POP_Q3,-50,-45)]:
        rows.append(_point('pop_yoy', '泡泡玛特集团季度收入同比', quarter, None, '%', '集团全球',
            'reported', '泡泡玛特', published, source, 'PDF 第1页，整体收益',
            '单季未审计经营数据，公告提供区间。', low=low, high=high, keywords='09992 泡泡玛特 景气'))
    for quarter, value, date_text, slug in [
        ('2026Q1', 51.4, '2026-05-26', 'MINISO-Group-Announces-March-Quarter-2026-Unaudited-Financial-Results'),
        ('2026Q2', 16.9, '2026-08-28', 'MINISO-Group-Announces-2026-June-Quarter-and-Interim-Unaudited-Financial-Results'),
        ('2026Q3', round((502.5/574.5-1)*100, 1), '2026-11-17', 'MINISO-Group-Announces-2026-September-Quarter-and-Nine-Month-Unaudited-Financial-Results'),
    ]:
        rows.append(_point('top_yoy', 'TOP TOY 品牌季度收入同比', quarter, value, '%', '品牌全球',
            'derived' if quarter.endswith('Q3') else 'reported', '名创优品', date_text, MINISO_IR+date_text+'-'+slug,
            'Financial Results · Revenue · TOP TOY brand', '品牌对外收入，单季、未经审计。',
            formula='(502.5 ÷ 574.5 − 1) × 100，原始金额单位为百万元人民币' if quarter.endswith('Q3') else None,
            keywords='泡泡玛特同行 TOP TOY 名创优品 09896'))
    for period, components in [('2025H1', [2850902, 2264882, 477680]), ('2026H1', [2575045, 1891637, 505730])]:
        rows.append(_point('pop_overseas', '泡泡玛特海外收入（按披露分区加总）', period,
            sum(components)/100000, '亿元人民币', '公司披露的亚太、美洲、欧洲及其他',
            'derived', '泡泡玛特', '2026-08-20', POP_H1, 'PDF 第24页，Revenue by regions',
            '沿用公司地域边界。2025H1 为 2026H1 中报列示的比较数。',
            formula='('+' + '.join(f'{v:,}' for v in components)+') 千元 ÷ 100,000', keywords='09992 境外 地区收入'))
    for period, publish, nsa, sa, mom in [('2026-09','2026-10-14',336.940,336.298,.6),
                                            ('2026-10','2026-11-10',337.511,337.476,.4)]:
        for series, label, value, unit, code, basis in [
            ('us_cpi_index','美国 CPI 总体未季调指数',nsa,'指数点','CPIAUCNS','未季调指数，1982–1984=100'),
            ('us_cpi_sa','美国 CPI 总体季调指数',sa,'指数点','CPIAUCSL','季调指数，1982–1984=100'),
            ('us_cpi_mom','美国 CPI 总体季调环比',mom,'%','CPIAUCSL','总体 CPI 季调月环比，BLS 发布精度'),
        ]:
            rows.append(_point(series, label, period, value, unit, '美国城市消费者', 'reported',
                '美国劳工统计局（BLS）', publish, 'https://fred.stlouisfed.org/data/'+code,
                '序列 '+code+'，'+period, basis,
                formula='(当月季调指数 ÷ 上月季调指数 − 1) × 100，按公告保留一位小数' if series.endswith('_mom') else None))
    rows.append(_point('us_cpi_yoy','美国 CPI 总体未季调同比','2026-10',None,'%','美国城市消费者',
        'missing','美国劳工统计局（BLS）','2026-11-10',BLS_OCT,'October 2026 12-Month Percent Changes',
        '2025-10 缺少总体 CPI 基期指数。'))
    rows.append(_point('us_cpi_yoy','美国 CPI 总体未季调同比','2026-09',3.74,'%','美国城市消费者',
        'derived','美国劳工统计局（BLS）','2026-10-14','https://fred.stlouisfed.org/data/CPIAUCNS',
        'CPIAUCNS，2026-09 与 2025-09','总体 CPI 未季调同比。', formula='(当月指数 ÷ 上年同月指数 − 1) × 100'))
    return rows


def _prepare(connection):
    from competition_evidence import seed as competition_seed
    connection.execute('''CREATE TABLE IF NOT EXISTS research_observations (
        id TEXT PRIMARY KEY, series TEXT NOT NULL, period TEXT NOT NULL,
        available_at TEXT NOT NULL, payload TEXT NOT NULL
    )''')
    connection.execute('CREATE INDEX IF NOT EXISTS observation_history ON research_observations(series, period, available_at)')
    _insert(connection, _seed())
    _insert(connection, competition_seed())


def _insert(connection, rows):
    connection.executemany('INSERT OR IGNORE INTO research_observations VALUES(?,?,?,?,?)',
        [(r['id'], r['series'], r['period'], r['available_at'], json.dumps(r, ensure_ascii=False)) for r in rows])


def ingest_us_cpi(snap):
    """Keep the latest observed revisions when the existing official feeds refresh."""
    from macro_trend import US_CPI_YOY, US_CPI_MOM
    us = snap.get('dated_us', {})
    specs = [
        (US_CPI_YOY, 'level_rows', 'us_cpi_index', '美国 CPI 总体未季调指数', '指数点', 3, None),
        (US_CPI_MOM, 'level_rows', 'us_cpi_sa', '美国 CPI 总体季调指数', '指数点', 3, None),
        (US_CPI_YOY, 'rows', 'us_cpi_yoy', '美国 CPI 总体未季调同比', '%', 2, '(当月指数 ÷ 上年同月指数 − 1) × 100'),
        (US_CPI_MOM, 'rows', 'us_cpi_mom', '美国 CPI 总体季调环比', '%', 1, '(当月季调指数 ÷ 上月季调指数 − 1) × 100'),
    ]
    with local_store.connection() as c:
        _prepare(c)
        for key, field, series, label, unit, digits, formula in specs:
            source = us.get(key) or {}
            stamp = source.get('fetched_at')
            if not stamp or source.get('status') not in ('live','official_fallback'):
                continue
            available = datetime.fromisoformat(stamp)
            if available.tzinfo is None:
                available = available.replace(tzinfo=timezone.utc)
            available_on = available.astimezone(RESEARCH_TIMEZONE).date().isoformat()
            for raw in (source.get(field) or [])[-18:]:
                period = raw['period']
                value = round(raw['value'], digits)
                stored = c.execute('''SELECT payload FROM research_observations
                    WHERE series=? AND period=? ORDER BY available_at DESC,rowid DESC LIMIT 1''',
                    (series, period)).fetchone()
                if stored and json.loads(stored['payload']).get('value') == value:
                    continue
                item = _point(series, label, period, value, unit, '美国城市消费者',
                    'derived' if formula else 'reported', '美国劳工统计局（BLS）',
                    raw.get('published_at'), source['source'], '序列 '+source['series_id']+' · '+period,
                    '本机采集的最新修订版本。按取得日记录可见性。',
                    formula=formula, available_at=available_on)
                item['checked_at'] = None
                _insert(c, [item])


def _date(value):
    if not value:
        return datetime.now(RESEARCH_TIMEZONE).date().isoformat()
    return date.fromisoformat(value).isoformat()


def search(query='', as_of=None, series=None):
    """One version per source-scoped metric and observation period at the cutoff."""
    cutoff = _date(as_of)
    with local_store.connection() as c:
        _prepare(c)
        rows = c.execute('''SELECT payload FROM research_observations
            WHERE available_at<=? AND (? IS NULL OR series=?)
            ORDER BY available_at DESC, rowid DESC''', (cutoff, series, series)).fetchall()
    terms = query.casefold().split()
    grouped = {}
    for row in rows:
        item = json.loads(row['payload'])
        searchable = ''.join((item['name']+item['keywords']+item['scope']+item['series']).casefold().split())
        if all(term in searchable for term in terms):
            grouped.setdefault((item['series'], item['period']), item)
    return sorted(grouped.values(), key=lambda r: (r['series'], r['period']))


def detail(identity, as_of=None):
    cutoff = _date(as_of)
    with local_store.connection() as c:
        _prepare(c)
        record = c.execute('SELECT * FROM research_observations WHERE id=? AND available_at<=?', (identity, cutoff)).fetchone()
        if not record:
            raise LookupError('数据记录不存在')
        versions = c.execute('''SELECT payload FROM research_observations WHERE series=? AND period=? AND available_at<=?
            ORDER BY available_at DESC, rowid DESC''', (record['series'], record['period'], cutoff)).fetchall()
        uses = c.execute('''SELECT DISTINCT
                json_extract(r.payload, '$.company.code') AS code,
                json_extract(r.payload, '$.company.name') AS name,
                json_extract(r.payload, '$.version') AS version, r.created_at,
                date(r.created_at, '+8 hours') AS created_on
            FROM records r, json_each(r.payload, '$.industry_panorama.observation_ids') j
            WHERE r.kind IN ('report','report_candidate') AND j.value=?
                AND date(r.created_at, '+8 hours')<=?
            ORDER BY r.created_at DESC LIMIT 20''', (identity, cutoff)).fetchall()
    return {'observation': json.loads(record['payload']),
            'versions': [json.loads(r['payload']) for r in versions],
            'reports': [dict(r) for r in uses]}


def toy_panorama(cutoff):
    rows = search(as_of=cutoff)
    market = [r for r in rows if r['series'].startswith('toy_')]
    peers = [r for r in rows if r['series'] in ('pop_yoy','top_yoy')]
    return {'market': market, 'peers': peers}


def publisher_key(url):
    parsed = urlsplit(str(url or ''))
    return parsed.path if parsed.hostname in ('www.hkexnews.hk', 'www1.hkexnews.hk') else parsed.netloc+parsed.path
