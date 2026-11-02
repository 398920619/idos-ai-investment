"""Saved company research, with a shared frozen view for screen and exports."""
import re
import copy
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from urllib.parse import urlencode
from starlette.concurrency import run_in_threadpool
import local_store
import research_quality
import report_export
from report_reader import frozen_view, display_date

router = APIRouter()
STATIC = Path(__file__).resolve().parents[1] / 'static'


def catalog():
    grouped = {}
    for kind in ('report', 'report_candidate'):
        for record in local_store.records(kind):
            report = record['payload']
            c = report.get('company') or {}
            code, version = c.get('code'), report.get('version')
            if not code or not version:
                continue
            row = grouped.setdefault(code, {'code': code, 'name': c.get('name') or code, 'versions': []})
            if any(v['version'] == version for v in row['versions']):
                continue
            row['versions'].append({
                'version': version, 'created_at': report.get('created_at'),
                'created_at_display':display_date(report.get('created_at')),
                'financial_period': c.get('report_date'), 'as_of': c.get('as_of'),
                'currency': c.get('currency'), 'record_kind': kind,
                'status': report.get('quality_gate', {}).get('status', '历史快照'),
                'reviewable': research_quality.complete(report) and not report.get('ai',{}).get('can_resume'),
                'can_resume': bool(report.get('ai', {}).get('can_resume')),
                'pipeline_version': report.get('ai', {}).get('pipeline_version', '旧流程'),
            })
    for row in grouped.values():
        row['versions'].sort(key=lambda v: v.get('created_at') or '', reverse=True)
        row['latest_at'] = row['versions'][0].get('created_at')
        row['version_count'] = len(row['versions'])
        row['latest_attempt_version']=row['versions'][0]['version']
        row['latest_reviewable_version']=next((v['version'] for v in row['versions'] if v['reviewable']),None)
    return {'companies': sorted(grouped.values(), key=lambda r: r.get('latest_at') or '', reverse=True),
            'note': '此目录直接读取本机已保存的报告，打开和导出不会更新数据或调用 AI。'}


def selected(code, version=None):
    if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,30}', code):
        raise ValueError('公司代码无效，请从已保存的公司目录选择')
    code = code.upper()
    if version:
        if not isinstance(version, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', version):
            raise ValueError('报告版本无效')
        return report_export.resolve(code, version)
    report = research_quality.latest(code, 'latest_attempt')
    if not report:
        raise LookupError('这家公司尚无已保存报告，请先完成或保存一次公司研究')
    return report


def supplement(report, business_version=None):
    """Select an explicit saved supplement; a newer business model is not implicit."""
    if not business_version:
        return report
    if not isinstance(business_version, str) or not re.fullmatch(r'[a-f0-9]{32}', business_version):
        raise ValueError('经营研究版本无效')
    row = next((r for r in local_store.records('business_research') if r['id'] == business_version), None)
    if not row:
        raise LookupError('所选经营研究版本不存在')
    model = row['payload']
    company = model.get('company') or model.get('input', {}).get('company') or {}
    if company.get('code') != report.get('company', {}).get('code') or company.get('report_version') != report.get('version'):
        raise ValueError('经营研究与所选公司或基础报告版本不一致')
    from business_research import render_markdown, render_summary
    result = copy.deepcopy(report)
    result['business_research'] = {'id':row['id'], 'created_at':row['created_at'],
                                  'version':model.get('version'), 'markdown':render_markdown(model),
                                  'summary_markdown':render_summary(model)}
    from business_charts import specs
    charts=specs(model)
    if charts:result['business_research']['charts']=charts
    return result


@router.get('/reports')
def report_page(code: str = None, version: str = None, business_version: str = None):
    # No fragment is supplied: browsers retain old #report-risk/#businessWorkspace.
    # The destination opens a frozen report and must never start stock analysis.
    params = {'tab': 'report'}
    for key, value in (('code', code), ('version', version), ('business_version', business_version)):
        if value is not None:
            params[key] = value
    return RedirectResponse('/analysis?' + urlencode(params), status_code=307,
                            headers={'Cache-Control': 'no-store'})


@router.post('/api/report-center/strategy-repair')
async def strategy_repair(request: Request):
    from discovery_api import require_local_origin
    import json
    require_local_origin(request)
    raw = await request.body()
    if len(raw) > 4096:
        raise HTTPException(413, detail='策略修复请求过大')
    try:
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError('请求须为对象')
        code, version = body.get('code'), body.get('version')
        if not isinstance(version, str) or not version:
            raise ValueError('须明确选择基础报告版本，不能自动切换最新版')
        base = await run_in_threadpool(selected, code, version)
        quadrants = body.get('quadrants')
        if quadrants is not None:
            if not isinstance(quadrants, list) or len(quadrants) > 4:
                raise ValueError('请选择 S、W、O、T 中需要修复的象限')
            if any(not isinstance(q, str) or q not in ('S', 'W', 'O', 'T') for q in quadrants):
                raise ValueError('策略象限无效')
            quadrants = list(dict.fromkeys(quadrants))
        run_id = body.get('resume_run_id')
        if run_id is not None and (not isinstance(run_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', run_id)):
            raise ValueError('恢复记录无效')
        from strategy_research import repair_strategy_report
        report = await run_in_threadpool(repair_strategy_report, base['company']['code'], version,
                                        quadrants=quadrants, resume_run_id=run_id)
        return {'report': report, 'view': frozen_view(report)}
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(404, detail=str(exc))


@router.get('/api/report-center')
def report_catalog():
    return catalog()


@router.post('/api/report-center/source-depth')
async def source_depth(request: Request):
    return await _source_operation(request, enrich=True)


@router.post('/api/report-center/source-check')
async def source_check(request: Request):
    return await _source_operation(request, enrich=False)


@router.post('/api/report-center/strategy-synthesis')
async def strategy_synthesis(request: Request):
    return await _source_operation(request, enrich='strategy-synthesis')


async def _source_operation(request, enrich):
    from discovery_api import require_local_origin
    import json
    require_local_origin(request)
    raw = await request.body()
    if len(raw) > 4096:
        raise HTTPException(413, detail='原文研究请求过大')
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict) or not payload.get('version'):
            raise ValueError('必须明确选择公司和基础报告版本')
        base = await run_in_threadpool(selected, payload.get('code'), payload['version'])
        if enrich:
            if enrich == 'strategy-synthesis':
                from strategy_synthesis import synthesize as supplement_sources
            else:
                from report_enrichment import enrich as supplement_sources
            report = await run_in_threadpool(supplement_sources, base)
            return {'report': report, 'view': frozen_view(report), 'ai_called': False}
        from research_channels import check
        return await run_in_threadpool(check, base['company']['code'])
    except (ValueError, TypeError) as error:
        raise HTTPException(400, detail=str(error))
    except LookupError as error:
        raise HTTPException(404, detail=str(error))


@router.get('/api/report-center/compare')
def compare_saved(code: str, version: str, baseline: str):
    from report_comparison import compare_reports
    try:
        if not version or not baseline:
            raise ValueError('比较必须明确指定两个保存版本，不能默认改读最新版本')
        return compare_reports(selected(code, version), selected(code, baseline))
    except ValueError as error:
        raise HTTPException(400, detail=str(error))
    except LookupError as error:
        raise HTTPException(404, detail=str(error))


@router.get('/api/report-center/report')
def report_detail(code: str, version: str = None, business_version: str = None):
    try:
        report = supplement(selected(code, version), business_version)
        return {'view': frozen_view(report), 'report': report}
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(404, detail=str(exc))


@router.get('/api/report-center/export')
async def report_download(code: str, version: str, format: str, scope: str = 'main', business_version: str = None):
    if format not in ('html', 'pdf', 'docx'):
        raise HTTPException(400, detail='请选择 HTML、PDF 或 Word')
    if scope not in ('main', 'full'):
        raise HTTPException(400, detail='请选择主报告或完整报告')
    try:
        report = await run_in_threadpool(selected, code, version)
        report = await run_in_threadpool(supplement, report, business_version)
        renderer = {'html': report_export.html, 'pdf': report_export.pdf, 'docx': report_export.word}[format]
        content = await run_in_threadpool(renderer, report, scope)
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(404, detail=str(exc))
    media = {'html': 'text/html; charset=utf-8', 'pdf': 'application/pdf',
             'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}[format]
    filename = 'IDOS_' + report['company']['code'] + '_' + report['version'][:12] + '_' + scope + ('_business_'+business_version[:8] if business_version else '') + '.' + format
    return Response(content, media_type=media,
                    headers={'Content-Disposition': 'attachment; filename="' + filename + '"',
                             'Cache-Control': 'no-store'})
