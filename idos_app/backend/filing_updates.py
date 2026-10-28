"""Bounded discovery and immutable, explicitly confirmed financial replacements.

Directory entries are discovery hints, never financial statement inputs. Preview
re-fetches a whole provider snapshot; it never merges individual periods.
"""
import copy
import json
import re
import time
import threading
from datetime import date, datetime, timezone
from urllib.parse import urlsplit

from input_alignment import report_date
from financial_derivation import finite

ALI_INDEX = 'https://www.alibabagroup.com/en-US/ir-financial-reports-financial-results'
_CACHE = {}
_LOCK = threading.Lock()
CORE = {'revenue':'营业收入','net_income':'归母净利润','equity':'归母净资产',
        'ocf':'经营现金流','capex':'资本开支','shares':'普通股股数','net_debt':'净债务'}


def iso(value):
    try:
        return report_date(value)
    except (ValueError, TypeError):
        return ''


def safe_pdf(url, hosts):
    p = urlsplit(str(url or ''))
    return p.scheme == 'https' and p.hostname in hosts and p.path.lower().endswith('.pdf')


def alibaba_links(raw):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(raw, 'html.parser')
    props = None
    for script in soup.find_all('script'):
        text = script.get_text()
        marker = 'window.__ICE_PAGE_PROPS__='
        if marker in text:
            props = json.JSONDecoder().raw_decode(text.split(marker,1)[1].lstrip())[0]
            break
    if not isinstance(props, dict):
        raise ValueError('阿里官方财报目录结构已变化，本次未完成自动发现')
    records = []
    for row in props.get('QuarterlyData', []) + props.get('dataListDatas', []):
        title = row.get('documentTitle','')
        urls = row.get('urls') or {}
        url = urls.get('pdf') or urls.get('presentationUrl')
        # The card PDF is sometimes held in the multilingual attachment list.
        if not url:
            url = next((x.get('url') for x in (row.get('multilingualDocumentFileInfos') or {}).get('en_US',[]) if str(x.get('name','')).lower().endswith('.pdf')), None)
        if not safe_pdf(url, {'data.alibabagroup.com','ali-home-data.oss-cn-hangzhou.aliyuncs.com'}):
            continue
        quarter = re.fullmatch(r'(March|June|September|December) Quarter (20\d{2}) Results', title)
        annual = re.fullmatch(r'FY (20\d{2}) (Annual|Interim) Report', title)
        if not quarter and not annual:
            continue
        # Alibaba's named FY ends in March; the interim belongs to the preceding
        # September. This issuer-specific calendar must not be applied to other HK issuers.
        period = (quarter[2]+{'March':'-03-31','June':'-06-30','September':'-09-30','December':'-12-31'}[quarter[1]] if quarter else
                  annual[1]+'-03-31' if annual[2]=='Annual' else str(int(annual[1])-1)+'-09-30')
        records.append({'title':title,'url':url,'reporting_period':period,
            'report_type':'季度业绩演示材料' if quarter else '年度' if annual[2]=='Annual' else '半年度',
            'published_at':None,'directory_date':row.get('documentPublishTimeLocal'),
            'provider':'阿里巴巴官方投资者关系网站','period_basis':'发行人财年目录标题；更新金额需另核对三表',
            'discovery_source':ALI_INDEX})
    if not records:
        raise ValueError('阿里官方目录未返回可识别的财报文件')
    return records


def discover(code, refresh=False):
    """Cache successful read-only scans briefly; failures never become 'up to date'."""
    if not isinstance(code,str) or not re.fullmatch(r'\d{5,6}',code):
        raise ValueError('财报更新检查目前支持 A 股与港股代码')
    with _LOCK:
        cached = _CACHE.get(code)
        if not refresh and cached and time.time()-cached[0] < 600:
            return copy.deepcopy(cached[1])
    import web_research as web
    rows, failures = [], []
    scope = '公开目录的有限扫描；未覆盖的公告、更正及漏页不能据此排除。公告目录不等于已核验财务金额。'
    try:
        if len(code)==6:
            from a_share_disclosures import documents
            rows = documents(code, include_quarters=True)
            scope += ' A 股：最近 540 天、最新 100 条公司公告，包含年报、半年报、一季报和三季报。三季报按年初至今累计期间识别，不视作单季。'
        elif code=='00700':
            from official_materials import TENCENT_REPORTS_INDEX, tencent_links
            final, _, raw = web.retrieve(TENCENT_REPORTS_INDEX, limit=3000000)
            rows = tencent_links(raw, final)
            if not rows:raise ValueError('腾讯官方目录未返回可识别的财报文件')
            for r in rows:
                r['report_type']='年度' if r['reporting_period'].endswith('12-31') else '半年度'
                r['discovery_source']=TENCENT_REPORTS_INDEX
            scope += ' 腾讯：官方年报及中期报告目录；季度公告尚未覆盖。目录未提供的披露日期保持空白。'
        elif code=='09988':
            _, _, raw = web.retrieve(ALI_INDEX, limit=3000000)
            rows = alibaba_links(raw)
            scope += ' 阿里：官方财报与当前季度目录；网站目录更新时间不当作公告发布日期。'
        else:
            scope += ' 此港股尚未接入可核验的自动公告目录。'
            failures.append('此公司的自动披露发现暂未覆盖；可核对交易所或发行人官网，不能认定财报已是最新。')
    except Exception as exc:
        from official_materials import failure_reason
        failures.append(failure_reason(exc))
    today = date.today().isoformat()
    rows = [r for r in rows if iso(r.get('reporting_period')) and r['reporting_period'] <= today and
            (not r.get('published_at') or iso(r['published_at']) and iso(r['published_at']) <= today)]
    # Pinned verified disclosures remain distinct from live directory observations.
    from upgrade.research_review import DISCLOSURES
    for r in DISCLOSURES.get(code,[]):
        if r['verified_at'] <= today and r['published_at'] <= today:
            rows.append({**r,'url':r['source'],'reporting_period':r['period'],'report_type':r['kind'],
                         'provider':'已核验的官方披露','discovery_source':'人工核验记录 '+r['verified_at']})
    result = {'code':code,'checked_at':datetime.now(timezone.utc).isoformat(),
              'status':'partial' if failures else 'checked', 'scope':scope,'failures':failures,
              'records':sorted(rows,key=lambda r:r['reporting_period'],reverse=True)[:12]}
    if not failures:
        with _LOCK:_CACHE[code]=(time.time(),copy.deepcopy(result))
    return result


def alignment(stock):
    """Require actual matching annual table rows, not a guessed global date."""
    from raw_evidence import get
    end = iso(stock.get('report_date'))
    errors, tables = [], []
    if not end or end > date.today().isoformat():errors.append('财报期末缺失、无效或尚未结束')
    if stock.get('snapshot_recovery') or stock.get('data_source')!='live':errors.append('本次未取得新的实时接口财报，恢复快照不能当作更新')
    if stock.get('user_overrides'):errors.append('候选数据含用户修改，不能作为接口更新')
    if not stock.get('financial_currency'):errors.append('财报原币未核验')
    for k in ('revenue','net_income','equity','shares'):
        if not finite(stock.get(k)) or k=='shares' and stock[k]<=0:errors.append(CORE[k]+'缺少有效值')
    annual_meta = False
    for ref in stock.get('raw_reports',[]):
        if ref.get('table') != '报告列表':continue
        try:
            raw=get(ref['id'])
            annual_meta = annual_meta or (raw.get('code')==stock.get('code') and any(
                iso(r.get('REPORT_DATE'))==end and r.get('REPORT_TYPE')=='年报'
                and iso(r.get('START_DATE')) and 360 <= (date.fromisoformat(end)-date.fromisoformat(iso(r['START_DATE']))).days <= 371
                and r.get('CURRENCY') in ({'CNY':'人民币','HKD':'港元','USD':'美元'}.get(stock.get('financial_currency')),stock.get('financial_currency'))
                for r in raw['rows']))
        except (ValueError,KeyError,TypeError):pass
    for name in ('利润表','资产负债表','现金流量表'):
        matched = False
        for ref in stock.get('raw_reports',[]):
            if ref.get('table')!=name:continue
            try:
                raw = get(ref['id'])
                if raw.get('code')!=stock.get('code') or raw.get('table')!=name:continue
                for row in raw['rows']:
                    period = iso(row.get('REPORT_DATE') or row.get('报告日期') or row.get('报告日') or row.get('报告期'))
                    if period!=end:continue
                    # Sina's A-share annual contract is calendar-year December.
                    # HK rows must explicitly identify a full-year report.
                    annual = (len(stock['code'])==6 and end.endswith('-12-31') or
                              len(stock['code'])==5 and annual_meta and row.get('DATE_TYPE_CODE')=='001')
                    if len(stock['code'])==5:
                        if str(row.get('SECURITY_CODE'))!=stock['code']:annual=False
                        if name!='资产负债表':
                            start=iso(row.get('START_DATE'))
                            if not start or not 360 <= (date.fromisoformat(end)-date.fromisoformat(start)).days <= 371:annual=False
                    if annual:matched=True
                    else:
                        errors.append(name+'包含非完整年度或发行人不符的同期期末记录')
            except (ValueError, KeyError, TypeError):continue
        tables.append({'table':name,'period':end,'status':'aligned' if matched else 'missing'})
        if not matched:errors.append(name+'缺少同一完整年度的原始记录；不能拼接季度或半年报')
    from financial_derivation import LABELS
    monetary=set(CORE) | (set(LABELS)-{'normalized_tax_rate','historical_tax_rate'}) | {'cash','minority_equity','ordinary_income_adjustment','other_equity_instruments','equity_bridge_adjustment','right_of_use_additions'}
    for key,meta in (stock.get('field_provenance') or {}).items():
        if key not in monetary or key=='shares' or stock.get(key) is None:continue
        supplied_period=meta.get('observation_period') or meta.get('period')
        p=iso(supplied_period)
        if supplied_period and not p:errors.append(CORE.get(key,LABELS.get(key,key))+'字段期间无效')
        if p and p!=end:errors.append(CORE.get(key,LABELS.get(key,key))+'字段期间与三表不一致')
        if meta.get('currency') and meta['currency']!=stock.get('financial_currency'):errors.append(CORE.get(key,LABELS.get(key,key))+'币种不一致')
        if key not in {'equity','cash','net_debt','minority_equity','other_equity_instruments','equity_bridge_adjustment'} and meta.get('start') and end:
            start=iso(meta['start'])
            if not start or not 360 <= (date.fromisoformat(end)-date.fromisoformat(start)).days <= 371:
                errors.append(CORE.get(key,LABELS.get(key,key))+'不是完整年度流量期间')
    return {'tables':tables,'issues':list(dict.fromkeys(errors))}


def metric_period(stock,key):
    if key=='shares':return stock.get('shares_as_of') or (stock.get('field_provenance',{}).get(key) or {}).get('observation_period') or '股数时点待核验'
    if key in ('dps','roe'):return stock.get(key+'_period') or (stock.get('field_provenance',{}).get(key) or {}).get('observation_period') or '期间待核验'
    return iso(stock.get('report_date'))


def valuation_context(assumptions,channel):
    if not isinstance(assumptions,dict) or not isinstance(channel,dict):raise ValueError('估值参数及渠道参数必须为对象')
    scenarios=assumptions.get('scenarios',{})
    if not isinstance(scenarios,dict) or set(scenarios)-{'base','bear','bull','tail'}:raise ValueError('情景参数格式错误')
    for v in scenarios.values():
        if not isinstance(v,dict) or any(not isinstance(v.get(k,{}),dict) for k in ('stock','assumptions')):raise ValueError('情景覆盖必须为对象')
        if v.get('stock'):raise ValueError('含财务覆盖的情景需要按新报告期重新核对')
    try:json.dumps({'assumptions':assumptions,'channel':channel},allow_nan=False)
    except (ValueError,TypeError):raise ValueError('估值参数不能包含非有限数值') from None
    return copy.deepcopy(assumptions),copy.deepcopy(channel)


def preview(base_id, assumptions=None, channel=None):
    from research_pack import get, build
    from upgrade.data_bridge import load_stock
    import local_store
    base=get(base_id)['stock'];code=str(base.get('code',''))
    if not re.fullmatch(r'\d{5,6}',code):raise ValueError('目前仅支持 A 股和港股财报更新')
    if base.get('data_source')=='sample':raise ValueError('离线样例不能作为真实财报更新的基础，请先切换实时数据')
    assumptions,channel=valuation_context(assumptions if assumptions is not None else base.get('default_assumptions') or {},channel if channel is not None else {})
    candidate=load_stock(code,'live',True,cache_write=False)
    check=alignment(candidate)
    if candidate.get('code')!=code:check['issues'].append('候选公司与当前公司不一致')
    old,new=iso(base.get('report_date')),iso(candidate.get('report_date'))
    if not old or not new or new<old:check['issues'].append('不能用较早或未知期间替换当前财报')
    if base.get('user_overrides'):check['issues'].append('当前快照含用户财务修改，请先恢复接口输入再检查更新')
    from research_pack import FIELDS
    from financial_derivation import LABELS
    labels={**CORE,**{k:v for k,v in {**FIELDS,**LABELS}.items() if k not in CORE and k!='price' and base.get(k)!=candidate.get(k)}}
    changes=[{'field':k,'label':label,'before':base.get(k),'after':candidate.get(k),
              'before_period':metric_period(base,k),'after_period':metric_period(candidate,k),'unit':'股' if k=='shares' else '%' if k=='roe' else '比例' if k.endswith('tax_rate') else '元/股' if k=='dps' else '金额',
              'before_currency':None if k=='shares' or k=='roe' or k.endswith('tax_rate') else base.get('dps_currency') if k=='dps' else base.get('financial_currency'),
              'after_currency':None if k=='shares' or k=='roe' or k.endswith('tax_rate') else candidate.get('dps_currency') if k=='dps' else candidate.get('financial_currency')} for k,label in labels.items()]
    for key in CORE:
        if finite(base.get(key)) and not finite(candidate.get(key)):check['issues'].append(CORE[key]+'在候选中丢失，保留现有输入')
    changed=old!=new or base.get('financial_currency')!=candidate.get('financial_currency') or any(r['before']!=r['after'] for r in changes)
    # Check all financial inputs, including annex corrections, not quote-only changes.
    from strategy_reuse import financial_scope
    changed=changed or financial_scope(base)!=financial_scope(candidate)
    from upgrade.engine import evaluate_base
    from financial_derivation import derive
    from upgrade.research import enrich
    previous_models=enrich(derive(copy.deepcopy(base)),copy.deepcopy(assumptions),channel,evaluate_base)['models']
    next_models=enrich(derive(copy.deepcopy(candidate)),copy.deepcopy(assumptions),channel,evaluate_base)['models']
    old_status={m['model']:m['status'] for m in previous_models}
    model_changes=[{'model':m['model'],'before':old_status.get(m['model']),'after':m['status'],'reason':m.get('reason')}
                   for m in next_models if old_status.get(m['model'])!=m['status']]
    for name,status in old_status.items():
        if status=='ok' and name not in {m['model'] for m in next_models}:model_changes.append({'model':name,'before':'ok','after':'not_listed','reason':'模型不再出现在候选路由中，需要人工核对'})
    for m in model_changes:
        if m['before']=='ok' and m['after'] in ('missing','error','not_listed'):check['issues'].append(m['model']+'在候选数据中缺少条件：'+str(m['reason'] or '请核对字段'))
    fx_change=None
    if len(code)==5 and candidate.get('financial_currency')!='HKD':
        from hk_fx import conversion
        fx_change={'before':conversion(base,base.get('financial_currency')),'after':conversion(candidate,candidate.get('financial_currency'))}
        if fx_change['before']['status']=='converted' and fx_change['after']['status']!='converted':
            check['issues'].append('候选快照缺少可靠汇率，保留当前已核验的换算快照')
    quote_changed=any(base.get(k)!=candidate.get(k) for k in ('price','currency','as_of')) or bool(fx_change and fx_change['before']!=fx_change['after'])
    kind='financial' if changed else 'quote_only' if quote_changed else 'unchanged'
    status='blocked' if check['issues'] else 'ready' if changed or quote_changed else 'unchanged'
    quotes=[{'label':'股价','before':base.get('price'),'after':candidate.get('price'),
             'before_currency':base.get('currency'),'after_currency':candidate.get('currency'),
             'before_at':base.get('as_of'),'after_at':candidate.get('as_of')}]

    result={'base_pack_id':base_id,'candidate_pack_id':build(candidate,staged=True)['id'],'code':code,
            'created_at':time.time(),'valuation_context':{'assumptions':assumptions,'channel':channel},'kind':kind,'fx_change':fx_change,'quotes':quotes,'model_changes':model_changes,'status':status,'alignment':check,'changes':changes,
            'note':'整份替换经过期间核对的接口快照；保留原始快照和已保存报告。目录线索不能代替财报取数。'}
    saved=local_store.add_record('filing_update_preview',result)
    return {**result,'id':saved}


def confirm(proposal_id,base_id, assumptions=None, channel=None):
    import local_store
    from research_pack import get
    with local_store.connection() as c:
        row=c.execute("SELECT payload FROM records WHERE id=? AND kind='filing_update_preview'",(proposal_id,)).fetchone()
    if not row:raise ValueError('更新预览不存在，请重新检查')
    p=json.loads(row[0])
    if p['base_pack_id']!=base_id:raise ValueError('当前快照已改变，请重新预览')
    if time.time()-p['created_at']>900:raise ValueError('更新预览已超过 15 分钟，请重新检查')
    if p['status']!='ready':raise ValueError('候选数据尚未通过更新核对')
    context=p.get('valuation_context')
    if context is None:raise ValueError('此预览早于参数核对升级，请重新预览')
    if assumptions is not None and {'assumptions':assumptions,'channel':channel or {}}!=context:raise ValueError('估值参数已改变，请重新预览')
    candidate=get(p['candidate_pack_id'],include_staged=True)['stock']
    from upgrade.data_bridge import publish_stock
    with local_store.connection() as c:
        c.execute("UPDATE records SET kind='research_pack' WHERE id=? AND kind='research_pack_candidate'",(p['candidate_pack_id'],))
        publish_stock(candidate,require_timestamp=True)
    return {**candidate,'research_pack_id':p['candidate_pack_id'],
            'financial_update':{'kind':p['kind'],'preview_id':proposal_id,'previous_pack_id':base_id,'confirmed_at':local_store.now()}}


def discovery_freshness(stock,scan):
    end=iso(stock.get('report_date'))
    rows=[r for r in scan.get('records',[]) if end and iso(r.get('reporting_period'))>end]
    return {'status':'newer_disclosure' if rows else 'unverified','financial_period':end,
        'compared_at':scan.get('checked_at'),'scope':scan.get('scope'),
        'note':('发现较新披露，尚未纳入当前年度模型；需继续核对完整期间与财务口径。' if rows else '有限目录检查未发现更晚期间，不能据此认定财报已是最新。')+(' 部分来源检查未完成。' if scan.get('failures') else ''),
        'records':[{'title':r['title'],'period':r['reporting_period'],'kind':r.get('report_type') or r.get('kind') or '披露',
                    'published_at':r.get('published_at') or '未核验','verified_at':'目录观察，金额未独立核验','source':r.get('url')} for r in rows]}
