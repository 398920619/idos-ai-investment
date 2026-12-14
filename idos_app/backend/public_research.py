"""Verified public full-PDF routes. Research opinions never replace financial inputs."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

# Dates and institutions checked against PDF covers, not search snippets or URL dates.
# Immutable hashes stop a changed file from silently inheriting the old metadata.
POPMART_REPORTS = (
    dict(title='泡泡玛特：中国表现依然突出，欧美淡季有所弱化，多元化业务加速推进',
         provider='信达证券', published_at='2026-05-13', language='zh', research_scope='公司点评',
         url='https://pdf.dfcfw.com/pdf/H3_AP202605131822276408_1.pdf',
         discovery_source='https://pdf.dfcfw.com/pdf/H3_AP202605131822276408_1.pdf',
         expected_sha256='0a8b341d547bfae6ab791ec51377a1e2739520c6f589020d552ec26d079a8883'),
    dict(title='POP MART: Concentration and operating cost concerns emerge',
         provider='辉立证券 / Phillip Securities (HK)', published_at='2026-05-13', language='en', research_scope='公司研究',
         url='https://research.cyberquote.com.hk/page/htm/kc/researchnews/img/260513e.pdf',
         discovery_source='https://www1.poems.com.hk/en-us/research-and-analysis/research-report/?codeval=9992&num=5312',
         publication_note='网页标注2026-05-14，PDF封面标注2026-05-13；采用PDF封面日期，保留差异。',
         expected_sha256='38c0720aa8843c04f0b5aef0e21da76a2d51ea9f97d16c1ce1e9dbc9d1860078'),
    dict(title='China / Hong Kong Consumer Sector: From 1H mixed bag to 2H25 winners',
         provider='星展集团研究 / DBS Group Research', published_at='2025-08-12', language='en', research_scope='行业研究，包含泡泡玛特；不可将同行事实归入本公司',
         url='https://www.dbs.com/content/article/pdf/AIO/082025/250812_insights_consumer_sector_from_1h_mixed_bag_to_2h25_winners.pdf',
         discovery_source='https://www.dbs.com/content/article/pdf/AIO/082025/250812_insights_consumer_sector_from_1h_mixed_bag_to_2h25_winners.pdf',
         expected_sha256='e12660fedac613e1f8f3b771e5c03c1f42280816f9beb635c1e411852e64eef3'),
    dict(title='泡泡玛特深度报告：从产品出海到文化出海，泡泡玛特全球化启示',
         provider='民生证券', published_at='2024-08-01', language='zh', research_scope='历史公司深度研究',
         url='https://pdf.dfcfw.com/pdf/H3_AP202408011638816429_1.pdf',
         discovery_source='https://pdf.dfcfw.com/pdf/H3_AP202408011638816429_1.pdf',
         expected_sha256='f99a2642a1c0f61779550b7a5ee67908d82cde2cb3d98d33fd6b6acf0fa73e81'),
    dict(title='轻工行业2026年中期投资策略：AI消费刚启幕，周期修复正当时',
         provider='国金证券', published_at='2026-06-09', language='zh',
         research_scope='行业策略，第5.3节包含泡泡玛特', observation_period='报告含2026Q1观察及后续预测',
         url='https://pdf.dfcfw.com/pdf/H3_AP202606101823410851_1.pdf',
         expected_sha256='0d0c14c1028ee0749612d71608308a258dc64c3f95c48961107e13f7a3b7631e'),
)

ACCESS_REQUIREMENTS = (
    dict(provider='萝卜投研 / Datayes', source='https://d.datayes.com/guide',
         status='接口需要账号Token及相应额度；未调用、未采购', note='普通阅读/下载权益不代表研报全文API权限，需核对具体接口返回。'),
    dict(provider='慧博投研', source='https://www.hibor.com.cn/',
         status='登录、下载权益和程序接入权限待核对；未接入', note='可见研报摘要不等于取得全文；未使用会员或客户端凭据。'),
    dict(provider='高盛 / Goldman Sachs', source='https://www.goldmansachs.com/what-we-do/research.html',
         status='完整个股研究需核对客户权限；未取得泡泡玛特全文', note='公开Insights不自动标为完整个股研报。'),
    dict(provider='摩根大通 / J.P. Morgan', source='https://markets.jpmorgan.com/cps/publicUnauthenticated/stp/Research',
         status='研究及数据分发需客户申请授权；未接入', note='未申请账号或研究权限，未执行付费操作。'),
    dict(provider='LSEG / S&P / FactSet 等研报数据库', source='https://www.spglobal.com/market-intelligence/en/solutions/investment-research',
         status='订阅及券商授权范围待核对；未采购', note='数据库订阅不能保证覆盖指定机构或指定公司的全文。'),
)


def collect(stock):
    if stock.get('code') != '09992':
        return {'documents': [], 'failures': []}
    from upgrade.documents_worker import extract_document

    def read(item):
        item = {**item, 'publication_basis': '原PDF封面日期与机构，绑定SHA256；并非根据网址猜测',
                'catalog_verified_at': '2026-11-23',
                'kind': '公开券商研报原文；机构观点与预测，未独立核验；仅代表报告时点，不替代当前财务数据',
                'rights_note': '原机构保留版权；仅本机研究与短引溯源，不提供全文再分发。'}
        try:
            doc = extract_document(item)
            # The binary file can be complete even if some scanned pages need OCR.
            doc['pdf_file_complete'] = True
            doc['text_extraction_complete'] = bool(doc.get('pages_total')) and doc.get('pages_parsed') == doc['pages_total'] and not doc.get('pages_unread')
            return doc, None
        except Exception as exc:
            from official_materials import failure_reason
            return {**item, 'metadata_only': True, 'text': '', 'pdf_file_complete': False,
                    'access_status': '正文未取得；不以目录或摘要代替'}, {'source': item['provider']+'：'+item['title'], 'reason': failure_reason(exc)}

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(read, deepcopy(POPMART_REPORTS)))
    return {'documents': [d for d, _ in results], 'failures': [f for _, f in results if f],
            'access_requirements': deepcopy(list(ACCESS_REQUIREMENTS))}
