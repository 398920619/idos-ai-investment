"""Explicit, bounded source checks. A working link is not proof of the opinion."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from datetime import datetime, timezone


def check(code):
    from public_research import POPMART_REPORTS
    from document_library import load
    from web_research import retrieve
    if code != '09992':
        return {'code': code, 'items': [], 'ai_called': False,
                'note': '固定全文渠道核验目前试点泡泡玛特；其他公司仍使用现有财报和公开资料采集流程。'}

    def probe(item):
        expected = item['expected_sha256']
        try:
            archive = load(expected)
        except (OSError, ValueError, TypeError):
            archive = None
        result = {k: item.get(k) for k in ('title', 'provider', 'published_at', 'url', 'discovery_source', 'research_scope')}
        result.update(checked_at=datetime.now(timezone.utc).isoformat(), expected_sha256=expected,
                      cached_pages=archive.get('pages_total') if archive else None,
                      independent_evidence=False)
        try:
            final, _, data = retrieve(item['url'], limit=16 * 1024 * 1024, allow_pdf=True)
            result.update(final_url=final, bytes=len(data), actual_sha256=hashlib.sha256(data).hexdigest())
            if not data.startswith(b'%PDF'):
                result.update(status='not_pdf', reason='来源返回的不是PDF，未当作全文。')
            elif result['actual_sha256'] != expected:
                result.update(status='changed', reason='文件内容已变化，原机构和日期标识未自动沿用，需重新核验。')
            else:
                result.update(status='verified_file', reason='本次网络读取成功，PDF指纹与已核对版本一致；不代表报告仍是最新或观点正确。')
        except Exception as error:
            from official_materials import failure_reason
            result.update(status='unavailable', reason=failure_reason(error))
        return result

    with ThreadPoolExecutor(max_workers=2) as pool:
        items = list(pool.map(probe, POPMART_REPORTS))
    return {'code': code, 'items': items, 'ai_called': False,
            'note': '区分网络可用、已保存正文、文字提取与观点核验。固定目录尚非全市场最新研报扫描；同一报告转载不增加独立证据数量。检查不改写研究版本，也不调用AI。'}
