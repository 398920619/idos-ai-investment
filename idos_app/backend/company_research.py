"""Collect actual external material before asking AI to interpret it."""
import json,subprocess,sys,hashlib,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import local_store as store
import web_research as web
from research_pack import get
from research_report import build,SECTIONS

BASE=Path(__file__).resolve().parents[1]/'upgrade'
SOURCE_WORKERS=4
OFFICIAL_PAGES={'MSFT':'https://www.microsoft.com/investor/', '00700':'https://www.tencent.com/investors/results/','09988':'https://www.alibabagroup.com/en-US/ir-financial-reports-financial-results','AAPL':'https://investor.apple.com/investor-relations/default.aspx','NVDA':'https://investor.nvidia.com/financial-info/financial-reports-and-sec-filings/default.aspx'}


def quote_matches(quote, documents):
    if not isinstance(quote,str) or not quote.strip():return False
    bodies=[re.sub(r'\s+','',str(d.get('text') or d.get('snippet') or '')) for d in documents]
    parts=[re.sub(r'\s+','',part) for part in re.split(r'…+|\.{3,}',quote) if part.strip()]
    return bool(parts) and all(len(part)>=8 and any(part in body for body in bodies) for part in parts)


def numeric_tokens(text):
    from decimal import Decimal
    # Exact token comparison avoids accepting 19 merely because a source says 2019.
    # Digits in established channel/technology terms are identifiers, not amounts.
    # Keep real years, percentages and nearby quantities subject to exact checks.
    text=re.sub(r'(?<![A-Za-z0-9])(?:O2O|B2B|B2C|C2C|D2C|P2P|2D|3D|4G|5G|6G)(?![A-Za-z0-9])','',text,flags=re.I)
    text=re.sub(r'(?<=\d)[,，](?=\d{3}(?:\D|$))','',text)
    return {Decimal(n) for n in re.findall(r'\d+(?:\.\d+)?',text)}

def official(stock):
    from official_materials import failure_reason
    if stock['code']=='00700':
        from official_materials import tencent_documents
        return tencent_documents()
    if stock['code']=='NVDA':
        from official_materials import nvidia_documents
        return nvidia_documents()
    failures=[];docs=[]
    try:
        page=web.read_page(OFFICIAL_PAGES[stock['code']])
        docs.append({**page,'title':'公司投资者关系网页','text':page['text'][:12000],'kind':'公司官网索引；导航及链接不作为经营证据','metadata_only':True})
    except Exception as exc:failures.append({'source':'公司官网索引','reason':failure_reason(exc)})
    if stock['code']=='MSFT':
        try:
            from official_materials import microsoft_release
            docs.append(microsoft_release())
        except Exception as exc:failures.append({'source':'微软最新官方业绩公告','reason':failure_reason(exc)})
        try:
            annual=web.read_page('https://www.microsoft.com/investor/reports/ar25/')
            docs.append({**annual,'title':'微软2025财年年报（历史经营材料）','kind':'2025财年历史经营披露；不得冒充最新财报或当前业务状态'})
        except Exception as exc:failures.append({'source':'微软2025财年年报','reason':failure_reason(exc)})
    return {'documents':docs,'failures':failures}

def news(stock):
    exe=BASE/'.venv/Scripts/python.exe'
    p=subprocess.run([str(exe) if exe.exists() else sys.executable,str(BASE/'news_worker.py'),stock.get('name') or stock['code']],capture_output=True,text=True,encoding='utf-8',timeout=25)
    rows=json.loads(p.stdout)
    if p.returncode or not isinstance(rows,list):raise ValueError('新闻供应器未返回可用记录')
    return [{'title':r.get('新闻标题'),'text':str(r.get('新闻内容') or '')[:1800],'url':r.get('新闻链接'),'published_at':r.get('发布时间'),'provider':r.get('文章来源'),'kind':'新闻线索，非财务事实'} for r in rows]

def filings(stock):
    exe=BASE/'.venv/Scripts/python.exe'
    timed_out=False
    try:
        process=subprocess.run([str(exe) if exe.exists() else sys.executable,str(BASE/'documents_worker.py'),stock['code'],'--progress'],capture_output=True,text=True,encoding='utf-8',timeout=240)
        output=process.stdout;failed=bool(process.returncode)
    except subprocess.TimeoutExpired as exc:
        output=exc.stdout or '';failed=timed_out=True
    if isinstance(output,bytes):output=output.decode('utf-8',errors='replace')
    result=None
    # A killed worker can leave a partial final line. Keep its last complete
    # checkpoint instead of throwing away already extracted company filings.
    for line in reversed(output.splitlines()):
        try:candidate=json.loads(line)
        except ValueError:continue
        if isinstance(candidate,dict) and isinstance(candidate.get('documents'),list):
            result=candidate;break
    if result is None:raise ValueError('财报研报采集超时，尚无可保留正文' if timed_out else '财报研报采集未完成')
    if failed:
        reason='采集进程超时' if timed_out else '采集进程中断'
        pending=result.get('pending_documents',[])
        result.setdefault('failures',[]).append({'source':'财报与券商研报',
            'reason':reason+'；已保留完成材料，未读文件仍是缺口'+('：'+'、'.join(pending) if pending else '')})
    return result


def collect(stock):
    documents=[];failures=[];directory=[];access_requirements=[]
    from research_dossier import collect_comparisons
    tasks={'新闻线索':lambda:news(stock)}
    if stock.get('code')=='09992':
        tasks['同行与政策原文']=lambda:collect_comparisons(stock)
        from public_research import collect as public_reports
        tasks['公开中英文研报全文']=lambda:public_reports(stock)
    from hk_disclosures import DOCUMENTS
    if re.fullmatch(r'\d{5,6}',stock['code']) or stock['code'] in DOCUMENTS:tasks['财报与券商研报']=lambda:filings(stock)
    if stock['code'] in OFFICIAL_PAGES:tasks['公司官网']=lambda:official(stock)
    if re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}',stock['code']):
        from us_disclosures import documents as sec_documents
        tasks['SEC 原始披露']=lambda:sec_documents(stock)
    if web.info()['configured']:
        tasks['公开网页搜索']=lambda:web.search((stock.get('name') or stock['code'])+' 年报 管理层 经营 风险')['items']
    else:failures.append({'source':'公开网页搜索','reason':'未配置搜索密钥；仍执行独立新闻供应器采集'})
    with ThreadPoolExecutor(max_workers=SOURCE_WORKERS) as pool:
        pending={name:pool.submit(fn) for name,fn in tasks.items()}
        for name,future in pending.items():
            try:
                result=future.result()
                if isinstance(result,dict):
                    documents.extend(result['documents']);failures.extend(result.get('failures',[]))
                    directory.extend(result.get('directory',[]))
                    access_requirements.extend(result.get('access_requirements',[]))
                else:documents.extend(result)
            except Exception as exc:
                from official_materials import failure_reason
                failures.append({'source':name,'reason':'采集进程超时' if isinstance(exc,subprocess.TimeoutExpired) else failure_reason(exc)})
    for d in documents:
        d['id']='D-'+hashlib.sha256(json.dumps(d,ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:20]
        d['retrieved_at']=store.now()
    unique={d.get('content_hash') or d.get('url') or d['id']:d for d in documents}
    return {'documents':list(unique.values()),'research_directory':directory,'failures':failures,'access_requirements':access_requirements,'collected_at':store.now(),'note':'公司披露、券商预测、新闻分开引用，不自动替换财务字段；完整PDF取得、文字提取、分析节选和观点核验分别标注；表格需原文复核，不同机构不等于独立证据。'}

def company_report(p):
    if not isinstance(p,dict) or not isinstance(p.get('pack_id'),str):raise ValueError('请先取得公司研究快照')
    pack=get(p['pack_id']);stock=pack['stock'];collection=collect(stock);evidence=[];ai={'reason':'未启用 AI，展示数据和已采集资料'}
    if isinstance(p.get('supplemental_text'),str) and p['supplemental_text'].strip():
        text=p['supplemental_text'][:60000]
        collection['documents'].append({'id':'U-'+hashlib.sha256(text.encode()).hexdigest()[:20],'title':'用户提供的补充材料','user_research':True,'text':text,'kind':'用户材料，未独立核验','published_at':None,'retrieved_at':store.now()})
    if p.get('supplemental_text') and collection['documents'] and isinstance(p.get('supplemental_metadata'),dict):
        meta=p['supplemental_metadata'];doc=collection['documents'][-1]
        for target,key in [('provider','institution'),('published_at','published_at'),('url','source'),('title','title')]:
            if isinstance(meta.get(key),str) and meta[key]:doc[target]=meta[key][:1500]
        doc['kind']='用户提交研报材料，出处信息由用户填写，尚未独立核验；仅提取部分文字'
    collection['_request']={k:p[k] for k in ('assumptions','channel','research_mode') if k in p}
    from research_freshness import cutoff, for_current_claims
    active_collection = for_current_claims(collection, cutoff({'company': stock}))
    collection['research_cutoff'] = active_collection['research_cutoff']
    # Financial values always remain in the frozen pack, outside the model response.
    if p.get('use_ai') is True:
        from research_claims import draft
        evidence,ai=draft(pack,active_collection)
    # Keep a useful, traceable reading entry when a chapter has no valid AI claim.
    for section,words in {'商业模式与价值链':['主要从事','主营业务','经营模式','業務回顧','BUSINESS REVIEW'],
                          '行业、竞争与市场边界':['核心竞争力','竞争优势','競爭優勢','IP運營'],
                          '产品、地区、渠道与经营驱动':['分产品','分行业','分部','地區','渠道'],
                          '管理层与公司治理':['关联交易','股权激励','董事长','企業管治','薪酬','股份獎勵']}.items():
        if any(e['section']==section for e in evidence):continue
        found=False
        for doc in active_collection['documents']:
            if doc.get('metadata_only') or not doc.get('content_hash'):continue
            text=str(doc.get('text',''))
            for word in words:
                pos=text.find(word)
                if pos<0:continue
                excerpt=text[max(0,pos-30):pos+300]
                page=re.findall(r'\[PDF页 (\d+)\]',text[:pos])
                evidence.append({'section':section,'claim':'原文阅读线索：'+excerpt,'source':doc['url']+('#page='+page[-1] if page else ''),
                    'as_of':doc.get('published_at'),'kind':'程序定位的原文摘录，未经AI解读；上下文及表格须打开原页核对',
                    'evidence_ids':[doc['id']],'mechanism':'这是原文材料，不自动证明竞争优势或治理质量','indicator':word,
                    'variable':'待结合上下文映射财务驱动','falsifier':'主体、期间或上下文不符则排除'})
                found=True;break
            if found:break
    return assemble_report(pack,p,collection,evidence,ai)


def assemble_report(pack,p,collection,evidence,ai):
    """Pure report assembly plus versioned save; reusable without additional AI calls."""
    stock=pack['stock']
    report=build({'stock':stock,'assumptions':p.get('assumptions',stock.get('default_assumptions',{})),'channel':p.get('channel',{}),'evidence':evidence}, freeze_industry=False)
    from research_dossier import question_coverage
    from research_freshness import cutoff, for_current_claims, recency
    at = cutoff(report)
    report['question_coverage']=question_coverage(for_current_claims(collection, at))
    report.update(research_pack_id=pack['id'],collection=collection,ai={k:v for k,v in ai.items() if k!='output'},collection_note=collection['note'])
    for key in ('strategy_diagnostics','strategy_audit','strategy_source_cards'):
        if key in ai:report[key]=ai[key]
    directory=collection.get('research_directory',[])
    report['research_comparison']=[{'institution':r.get('机构'),'published_at':r.get('日期'),'title':r.get('报告名称'),
        'url':r.get('报告PDF链接'),'forecasts':{k:v for k,v in r.items() if '盈利预测' in k},
        'status':'预测仅供比较，未到期与已到期预测须分开回测；尚未评价研究质量'} for r in directory[:10]
        if r.get('机构') and recency(r.get('日期'), at) in ('preferred','supplement') and any('盈利预测' in k for k in r)]
    if report['research_comparison']:
        block='\n### 机构预测原始对照\n报告发布时间与预测年份分别列出。历史预测不是当前一致预期；不按评级给机构排名，也不将预测写成已实现财务数据。\n'
        block+='接口按当前年度命名的预测列，可能与历史研报的预测年度不一致；以下保留原列名，未逐项对齐原文前不横向比较、不计算一致预期。\n'
        for r in report['research_comparison']:
            block+='\n- '+str(r['institution'])+' ｜ '+str(r['published_at'])+' ｜ ['+str(r['title'])+']('+str(r['url'])+')\n'
            block+='  原接口预测字段：'+json.dumps(r['forecasts'],ensure_ascii=False)+'\n'
        block+='\n研究质量复核：来源可追溯性、假设可复算性、反对证据、预测到期误差分别评估；目前未自动打分。\n'
        report['markdown']=report['markdown'].replace('## 市场预期与研究分歧','## 市场预期与研究分歧\n'+block)
    report['markdown']+='\n\n## 本次资料采集\n'+collection['note']+'\n'+str(ai.get('reason') or 'AI已按采集资料提出待核验推论')
    for d in collection['documents']:report['markdown']+='\n- '+str(d.get('title'))+' ｜ '+str(d.get('published_at') or '日期未知')+' ｜ '+str(d.get('url') or '本地财务快照，见数据完整性章节')
    for f in collection['failures']:report['markdown']+='\n- 未完成：'+f['source']+'：'+f['reason']
    for reason in ai.get('validation_exclusions',[]):report['markdown']+='\n- 已排除：'+reason
    from research_quality import attach
    attach(report,collection)
    from report_reader import frozen_view
    from industry_panorama import attach_competition
    report['industry_panorama'] = attach_competition(frozen_view(report)['industry_panorama'], report)
    if report.get('display_notice'):
        report['reader_markdown']='> '+report['display_notice']+'\n\n'+report['reader_markdown']
    previous_version=report['version']
    report['audit_markdown']=report['markdown'].split('# 核验附录\n\n',1)[-1]
    report['version']=hashlib.sha256(json.dumps({k:v for k,v in report.items() if k not in ('version','markdown')},sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    report['markdown']=report['markdown'].replace(previous_version,report['version'])
    report['audit_markdown']=report['audit_markdown'].replace(previous_version,report['version'])
    report['markdown']=report['reader_markdown']+'\n\n'+report.get('strategy_markdown','')+'\n\n# 核验附录\n\n'+report['audit_markdown']
    report['record_id']=store.add_record('report' if report['quality_gate']['status']=='ready_for_review' else 'report_candidate',report)
    return report


def resume_report(run_id,code):
    from research_stages import restore_run,research_task_kind
    from research_claims import draft
    saved=restore_run(run_id)
    if saved['code']!=code:raise ValueError('研究任务与公司不一致')
    if research_task_kind(saved)=='strategy_repair':
        from strategy_research import repair_strategy_report
        return repair_strategy_report(code,saved['strategy_source_version'],resume_run_id=run_id)
    pack,collection=saved['pack'],saved['collection']
    evidence,ai=draft(pack,collection,resume_run_id=run_id)
    return assemble_report(pack,collection.get('_request',{}),collection,evidence,ai)
