"""Versioned, manually checked public outlooks, separate from local forecasts.

These are attributed institutional projections, never actual observations or an
IDOS calibrated forecast. Loading this catalogue performs no network or AI call.
"""
from copy import deepcopy
from datetime import date, datetime
from zoneinfo import ZoneInfo
from fastapi import APIRouter, HTTPException

router = APIRouter()
CATALOG_VERSION = 'official-outlooks/20261020.2'
CHECKED_AT = '2026-10-20'
IMF = {
    'institution': 'IMF', 'publication': 'World Economic Outlook, October 2026',
    'published_at': '2026-10-13',
    'source_url': 'https://www.imf.org/-/media/files/publications/weo/2026/october/english/text.pdf',
    'landing_url': 'https://www.imf.org/en/publications/weo/issues/2026/10/13/world-economic-outlook-october-2026',
    'information_cutoff': '2026-10-01',
}
OECD = {
    'institution': 'OECD', 'publication': 'Economic Outlook, Interim Report September 2026',
    'published_at': '2026-09-23',
    'source_url': 'https://www.oecd.org/content/dam/oecd/en/publications/reports/2026/09/oecd-economic-outlook-interim-report-september-2026_8312492f/f751d02b-en.pdf',
    'landing_url': 'https://www.oecd.org/en/publications/oecd-economic-outlook-interim-report-september-2026_f751d02b-en.html',
    'information_cutoff': None,
}
WORLD_BANK = {
    'institution': '世界银行', 'publication': 'Global Economic Prospects, June 2026',
    'published_at': '2026-06-11',
    'source_url': 'https://thedocs.worldbank.org/en/doc/2b672b3b0415d6b66c45b66579db4ef5-0050012026/related/GEP-Jun-2026-gdp-growth.pdf',
    'landing_url': 'https://www.worldbank.org/en/news/press-release/2026/06/11/global-economic-prospects-june-2026-press-release',
    'information_cutoff': None,
    'source_note': '保留已核对的6月出版物，不代表截至今天的最新世行观点；机构会另行修订预测。',
}


def _entries(source, series_id, values, locator, years=(2026, 2027)):
    metric = 'GDP' if series_id.endswith('gdp') else 'CPI'
    return [{**source, 'id': source['institution'].lower()+'-2026-'+series_id+'-'+str(year),
             'series_id': series_id, 'country': '中国' if series_id.startswith('cn') else '美国',
             'metric': metric, 'target_year': year, 'value': value, 'unit': '%',
             'basis': '全年实际GDP同比' if metric == 'GDP' else '全年平均CPI涨幅',
             'basis_id': 'annual_real_gdp_growth' if metric == 'GDP' else 'annual_average_cpi',
             'locator': locator, 'checked_at': CHECKED_AT, 'status': 'institution_forecast',
             'verification': '官方原始PDF表格/正文已核对；预测能否兑现尚未验证'}
            for year, value in zip(years, values)]


REFERENCES = (
    _entries(IMF, 'cn_gdp', (4.5, 4.0), '附表1.1.2，中国行；印刷页40 / PDF第56页')+
    _entries(IMF, 'cn_cpi', (1.0, 1.4), '附表1.1.2，中国行，Consumer Prices；印刷页40 / PDF第56页；年均口径见脚注1')+
    _entries(IMF, 'us_gdp', (2.3, 2.3), '附表1.1.3，美国行；印刷页41 / PDF第57页')+
    _entries(IMF, 'us_cpi', (3.6, 2.8), '附表1.1.3，美国行，Consumer Prices；印刷页41 / PDF第57页；年均口径见脚注1')+
    _entries(OECD, 'cn_gdp', (4.5, 4.2), '正文第15段；印刷页14 / PDF第16页')+
    _entries(OECD, 'us_gdp', (2.2, 2.1), '正文第13段；印刷页14 / PDF第16页')+
    _entries(OECD, 'cn_cpi', (1.4, 1.9), '正文第17段；印刷页15 / PDF第17页')+
    _entries(OECD, 'us_cpi', (3.6, 2.6), '正文第16段；印刷页15 / PDF第17页')+
    _entries(WORLD_BANK, 'cn_gdp', (4.2, 4.3, 4.2), '表1.1，中国行，2026f/2027f/2028f；官方单页PDF第1页（完整报告印刷页4）', years=(2026, 2027, 2028))+
    _entries(WORLD_BANK, 'us_gdp', (2.2, 2.1, 2.0), '表1.1，美国行，2026f/2027f/2028f；官方单页PDF第1页（完整报告印刷页4）', years=(2026, 2027, 2028))
)


def public_outlook(as_of=None):
    as_of = as_of or datetime.now(ZoneInfo('Asia/Shanghai')).date()
    if isinstance(as_of, str):
        as_of = date.fromisoformat(as_of)
    rows = []
    for original in REFERENCES:
        if date.fromisoformat(original['published_at']) > as_of:
            continue
        if original['target_year'] not in range(as_of.year, as_of.year+3):
            continue
        row = deepcopy(original)
        row['age_days'] = (as_of-date.fromisoformat(row['published_at'])).days
        row['freshness'] = 'older_publication' if row['age_days'] > 120 else 'checked_publication'
        rows.append(row)
    return {
        'schema': 'macro-public-outlook/1', 'catalog_version': CATALOG_VERSION,
        'checked_at': CHECKED_AT, 'as_of_date': as_of.isoformat(),
        'years': list(range(as_of.year, as_of.year+3)), 'rows': rows,
        'primary_status': 'not_established',
        'primary_note': 'IDOS尚未建立通过独立年度验证的主预测；机构展望与本机统计对照分别展示，不合成为未经验证的共识。',
        'refresh_policy': '这是本次核对并随软件保存的机构出版物版本，不是实时机构接口；本地六小时检查仅更新原有宏观观测与统计预测。新增机构版本需另行核对收录。',
        'missing_year_note': '未收录年份表示本版本尚未取得可核对原始数值，不代表机构没有发布；不延用上年数值，也不从第三方转载补齐。',
        'note': '机构预测不是已实现数据。不同发布日期和假设下的差异不是概率区间；CPI全年平均涨幅与十二月同比不可直接混比。',
        'ai_called': False,
    }


@router.get('/api/economy/outlook')
def outlook(as_of: str = None):
    try:
        return public_outlook(as_of)
    except (TypeError, ValueError):
        raise HTTPException(400, detail='观察日期须为有效的YYYY-MM-DD')
