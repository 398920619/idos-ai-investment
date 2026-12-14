"""Local-only versioned business-model workbench API."""
import re
import json
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Request
import business_research as engine
import local_store

router = APIRouter(prefix='/api/business')


@router.get('/industry-reference')
def industry_reference(code: str = ''):
    from industry_growth import public_reference
    return {'input': public_reference(code.strip()), 'ai_called': False,
            'note': '当前公开资料参考，须明确选择引入；不代表所选历史报告时点已经可得，未写入数据库。'}


def _report(code, version=None):
    if not code:
        if version:
            raise ValueError('绑定报告版本时必须提供公司代码')
        return None
    from report_center import selected
    try:
        return selected(code, version)
    except LookupError:
        if version:
            raise
        return None


@router.get('/default')
def defaults(code: str = '', report_version: str = None):
    try:
        report = _report(code, report_version)
        from business_sources import for_report
        company=(report or {}).get('company') or {};stock=((report or {}).get('snapshot') or {}).get('stock') or {}
        return {'input': engine.default_input(code, report), 'reference_facts': engine.reference_facts(report),
                'draft_context':{'financial_period':company.get('report_date') or '', 'financial_currency':stock.get('financial_currency') or stock.get('reporting_currency') or ''},
                'operating_references':for_report(report),
                'canvas_questions': {k: {'title': v[0], 'question': v[1]} for k, v in engine.CANVAS.items()},
                'ai_called': False, 'note': '初始材料来自已保存报告；不自动填充缺失的单店/客户数据，不联网或调用AI'}
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(404, detail=str(exc))


@router.post('/calculate')
async def calculate(request: Request):
    from studio_api import body
    payload = await body(request)
    try:
        should_save = payload.get('save', False)
        if type(should_save) is not bool:
            raise ValueError('save 必须明确为 true 或 false')
        data = payload.get('input', payload)
        model = engine.build(data)
        company = model['company']
        # Resolve every binding server-side, preventing cross-company report IDs.
        report = _report(company['code'], company['report_version'] or None)
        if company['report_version'] and not report:
            raise ValueError('绑定报告不存在')
        model['reference_facts'] = engine.reference_facts(report)
        model['created_at'] = datetime.now(timezone.utc).isoformat()
        model['markdown'] = engine.render_markdown(model)
        if should_save:
            if not company['code']:
                raise ValueError('保存版本前请填写公司代码')
            if not company['report_version']:
                raise ValueError('保存版本前请先选择这家公司的已保存报告版本')
            rid = uuid.uuid4().hex
            stamp = model['created_at']
            # Freeze the model and its audit row in one transaction.
            with local_store.connection() as connection:
                connection.execute('INSERT INTO records VALUES(?,?,?,?,?)', (rid, 'business_research',
                    json.dumps(model, ensure_ascii=False, allow_nan=False), stamp, stamp))
                connection.execute('INSERT INTO audit(action,target,payload,created_at) VALUES(?,?,?,?)',
                    ('business_research_saved', rid, json.dumps({'code': company['code'],
                     'report_version': company['report_version'], 'content_hash': model['content_hash']},
                     ensure_ascii=False), stamp))
            return {'id': rid, 'result': model, 'model': model, 'saved': True, 'ai_called': False}
        return {'result': model, 'model': model, 'saved': False, 'ai_called': False}
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        raise HTTPException(400, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(404, detail=str(exc))


@router.get('/history')
def history(code: str = ''):
    code = code.strip().upper()
    if code and not re.fullmatch(r'[A-Z0-9._-]{1,30}', code):
        raise HTTPException(400, detail='公司代码无效')
    items, records = [], []
    for row in local_store.records('business_research'):
        p = row['payload']
        if code and p.get('company', {}).get('code') != code:
            continue
        items.append({'id': row['id'], 'created_at': row['created_at'], 'company': p['company'],
                      'status': p['status'], 'summary': p['summary'], 'content_hash': p['content_hash']})
        records.append(row)
    return {'items': items, 'records': records, 'ai_called': False}


def get_version(rid):
    if not re.fullmatch(r'[a-f0-9]{32}', rid):
        raise ValueError('商业研究版本ID无效')
    row = local_store.get_record('business_research', rid)
    if row:
        return {'id': rid, 'model': row['payload'], 'payload': row['payload'], 'ai_called': False}
    raise LookupError('商业研究版本不存在')


@router.get('/versions/{rid}')
def version(rid: str):
    try:
        return get_version(rid)
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(404, detail=str(exc))
