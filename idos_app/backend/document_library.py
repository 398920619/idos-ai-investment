"""Content-addressed, local full-page archive. Extraction is not verification."""
import json
import re
import os
import uuid
from threading import Lock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'upgrade/cache/public-disclosures'
_ARCHIVE_LOCKS = tuple(Lock() for _ in range(64))


def path(digest):
    if not isinstance(digest, str) or not re.fullmatch('[a-f0-9]{64}', digest):
        raise ValueError('文档指纹不正确')
    return ROOT / (digest + '.pages.json')


def archive(reader, digest):
    target = path(digest)
    # Concurrent requests for the same document can race os.replace on Windows.
    # Check for an existing index inside the lock, before extracting any pages.
    with _ARCHIVE_LOCKS[int(digest[:2], 16) % len(_ARCHIVE_LOCKS)]:
        return _archive(reader, digest, target)


def _archive(reader, digest, target):
    if target.exists():
        saved = json.loads(target.read_text(encoding='utf-8'))
        if saved.get('schema') == 1 and saved.get('pages_total') == len(reader.pages):
            return saved
    pages = []
    for number, page in enumerate(reader.pages, 1):
        try:
            text = page.extract_text() or ''
            pages.append({'page': number, 'text': text, 'status': 'parsed' if text.strip() else 'needs_ocr'})
        except Exception as exc:
            pages.append({'page': number, 'text': '', 'status': 'failed', 'reason': type(exc).__name__})
    result = {'schema': 1, 'content_hash': digest, 'pages_total': len(pages), 'pages': pages,
              'note': '逐页文字提取；图片未OCR，表格和脚注布局未独立核验。'}
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.' + uuid.uuid4().hex + '.tmp')
    temporary.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    os.replace(temporary, target)
    return result


def load(digest):
    target = path(digest)
    if not target.exists():
        return None
    return json.loads(target.read_text(encoding='utf-8'))


def full_text(document):
    digest = document.get('content_hash')
    saved = load(digest) if digest and re.fullmatch('[a-f0-9]{64}', digest) else None
    if not saved:
        return str(document.get('text') or document.get('snippet') or '')
    return '\n\n'.join('[PDF页 %s]\n%s' % (p['page'], p['text']) for p in saved['pages'])


def locate(document, quote):
    digest = document.get('content_hash')
    saved = load(digest) if digest and re.fullmatch('[a-f0-9]{64}', digest) else None
    if not saved or not quote:
        return []
    clean = lambda s: re.sub(r'\s+', '', s)
    return [p['page'] for p in saved['pages'] if clean(quote) in clean(p['text'])]
