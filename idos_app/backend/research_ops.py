"""Auditable research workflow. No code execution or pretend deployment endpoints."""
import asyncio
import hashlib
import json
import math
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
import local_store as store

ROOT=Path(__file__).resolve().parents[1]
LOCK=threading.Lock()
RUNTIME={'running':False,'next_run':None}

def baseline():
    h=hashlib.sha256()
    for folder in ('backend','static','upgrade'):
        for root,dirs,files in os.walk(ROOT/folder):
            dirs[:]=sorted(d for d in dirs if d not in ('cache','.venv','__pycache__','vendor'))
            for name in sorted(files):
                p=Path(root)/name
                if p.suffix not in ('.py','.js','.html','.css'):continue
                h.update(p.relative_to(ROOT).as_posix().encode());h.update(p.read_bytes())
    return h.hexdigest()

def status():
    import candidate_manager
    rows=store.records('suggestion')
    rank={'P0':0,'P1':1,'P2':2,'P3':3}
    rows.sort(key=lambda r:(r['payload'].get('category')=='engineering',rank.get(r['payload'].get('priority'),4),r['payload'].get('title','')))
    active=[r for r in rows if r['payload'].get('schema')=='idos-advice/2' and r['payload'].get('category')!='engineering'
            and r['payload'].get('observation_status')=='detected' and r['payload'].get('status') not in ('暂缓','拒绝','确认已解决')]
    return {'mode':'advice_first','settings':store.setting('inspection',{'enabled':True,'minutes':60}), 'runtime':dict(RUNTIME),'last_run':store.setting('last_inspection'), 'executor':candidate_manager.policy(),'suggestions':rows,'top_suggestions':active[:3],'candidates':candidate_manager.catalog(),'note':'规则诊断只检查已保存研究和已加载数据；没有发现问题不代表研究已被证实。本地服务停止或电脑关机时巡检停止。'}


def finding(key,title,evidence,path,proposal,priority,*,impact,cause,minimum,full,cost,acceptance,inaction,category='research',worth='建议处理',limitations='规则发现线索；尚未复现完整运行或独立核验研究结论。'):
    return {'key':key,'title':title,'evidence':json.dumps(evidence,ensure_ascii=False,sort_keys=True),'files':[path],
            'proposal':proposal,'priority':priority,'category':category,'impact':impact,'root_cause':cause,
            'minimum_solution':minimum,'full_solution':full,'cost':cost,'acceptance':acceptance,
            'inaction_cost':inaction,'recommendation':worth,'limits':limitations}


def report_findings():
    """Inspect latest saved attempts, never turn coverage into a truth score."""
    from research_quality import readiness
    latest={}
    for kind in ('report','report_candidate'):
        for row in store.records(kind)[:100]:
            p=row['payload'];code=p.get('company',{}).get('code')
            if not code or not isinstance(p.get('sections'),list):continue
            if code not in latest or row['created_at']>latest[code]['created_at']:latest[code]=row
    result=[]
    for code,row in sorted(latest.items()):
        p=row['payload'];gate=readiness(p);company=p.get('company',{});name=str(company.get('name') or code)
        example={'code':code,'name':name,'record_id':row['id'],'version':p.get('version'),'saved_at':row['created_at'],
                 'reproduce':'公司报告中心选择此公司与版本，核对相应章节及证据附录；这是保存时快照。'}
        if gate['missing']:
            result.append(finding('report_quality_'+code,name+'：关键研究问题尚未形成可审阅证据链',
                {**example,'missing':gate['missing'],'checks':[c for c in gate['checks'] if not c['passed']]},'backend/research_quality.py',
                '按缺项逐条补齐可追溯证据、推理及反证，先完成影响决策最大的研究问题。','P1',
                impact='当前快照不足以支持完整公司判断；增加篇幅或填满 SWOT 不能消除缺口。',
                cause='保存结果未达到列明的最低证据链条件；究竟是采集不足、材料分配还是生成过滤导致，尚待逐项定位。',
                minimum='先挑缺项中的一个核心问题，定位已有年报原文；材料不足就列出具体待补资料，已有材料则重跑对应阶段。',
                full='按研究问题建立材料索引、独立反方核验与阶段重试，并对三个不同市场的真实案例验收。',
                cost='读取已保存快照不调用 AI；补采公开材料通常无模型费用，重新解读会调用 AI；工时和 token 量尚未测定。',
                acceptance='同一公司新旧版本逐项对照：缺项有合格证据链或明确剩余阻断；引用可回原页，旧快照保持不变；不以字数作为通过标准。',
                inaction='报告可能仍可阅读，但缺失章节无法承担投资判断依据。'))
        if gate['strategy_missing']:
            result.append(finding('report_strategy_'+code,name+'：SWOT / TOWS 仍有缺项',
                {**example,'missing':gate['strategy_missing']},'backend/research_claims.py','先查缺项的来源、过滤原因与策略关联，避免盲目重复生成。','P2',
                impact='正反分析或策略关联不完整；八格齐全本身也不能证明观点可信。',
                cause='当前快照缺少对应有效记录；仅靠覆盖结果无法区分没有资料与生成、验证失败。',
                minimum='查看该版本阶段日志与原文，定位一个缺项是否有足够来源，再只恢复相应阶段。',
                full='建立跨版本缺项原因分类、阶段恢复与真实案例回归，TOWS 明确引用对应 SWOT 论点。',
                cost='日志核查和规则验证不调用 AI；只有恢复生成阶段时耗用 tokens，具体数量未知。',
                acceptance='指定缺项在同案例重试后可稳定呈现，策略能追溯论点和来源；无资料时明确缺口，不填空泛建议。',
                inaction='用户无法完整检查威胁或由论点推导行动；若核心研究尚缺证据，先补核心问题。'))
        collection=p.get('collection') or {};failures=collection.get('failures') or []
        if failures:
            result.append(finding('report_sources_'+code,name+'：资料采集存在已记录失败',
                {**example,'failures':[{k:str(f.get(k) or '')[:800] for k in ('source','reason')} for f in failures[:10]],'total_failures':len(failures)},
                'backend/company_research.py','按失败源逐项验证可用替代来源，优先取得原始披露，避免先购买新服务。','P1',
                impact='遗漏资料可能造成管理层、竞争或财务分析缺失；采集成功也不等于事实已独立核验。',
                cause='以每个失败记录的原因作为排查入口；尚未证明是供应商、网络、解析还是权限问题。',
                minimum='复现一个影响核心问题的失败，检查官方原文和已保存档案能否替代，只重试必要来源。',
                full='为来源建立超时、失败分类、来源优先级和原文档案；明确各源覆盖范围与使用成本。',
                cost='先使用现有公开来源；是否需要付费取决于覆盖验证，当前不承诺免费全覆盖，工时未知。',
                acceptance='原失败有成功原文或明确不可用说明，来源日期和页码可追溯；缺源不得被伪造数字替代。',
                inaction='重复生成可能继续消耗 tokens，且不能补回根本不存在的资料。'))
        blocked=[{'model':m.get('model'),'status':m.get('status'),'reason':m.get('reason')} for m in p.get('valuation',{}).get('models',[])
                 if m.get('status') in ('missing','error','failed')]
        if blocked:
            result.append(finding('report_valuation_'+code,name+'：可计算性仍有阻断',
                {**example,'blocked_models':blocked},'upgrade/engine.py','逐模型核实适用性、输入口径和可自行推导字段。','P1',
                impact='当前快照不能给出这些模型的数值；不能用缺项模型与已算出的模型作完整比较。',
                cause='保存的模型阻断原因见证据；需要区别真实缺数、口径冲突和模型不适用，不能保证所有模型都应该出值。',
                minimum='选一个适用且影响结论的模型，将所需字段与现有财报逐项核对，能由报表推导的给出公式和原值。',
                full='建立分行业输入映射、会计口径与币种核对、推导字段交叉校验和模型往返检查。',
                cost='数学复算通常不调用 AI；原始报表采集与映射维护工时未知，若用 AI 辅助解析另计 tokens。',
                acceptance='模型出值可用原始字段复算；适用性与缺项原因准确，币种和期间一致；无法计算的仍明确阻断。',
                inaction='用户只能查看部分估值，可能把接口缺数误认为公司不适合某模型。'))
    return result


def source_findings():
    findings=[]
    from web_research import info
    if not info()['configured']:
        findings.append(finding('web_search','网页搜索未配置：先评估直接来源是否足够',{'configured':False,'reproduce':'读取搜索配置状态；不读取或展示任何密钥。'},
            'backend/web_research.py','先验证当前官方直连与档案覆盖，再决定是否配置搜索服务。','P2',
            impact='广泛发现新网页受限，已实现的官方直连与公开材料采集仍可运行。',cause='本地没有可用的搜索服务配置；这不能证明所有数据接口都失败。',
            minimum='用三个实际缺资料的问题检查官方直连是否足够，记录仍缺失的来源。',full='比较搜索服务召回、失败率和实测费用，再配置预算与来源核验。',
            cost='配置工时未知；搜索服务是否收费及免费额度需要实际确认，不能假定零成本。',acceptance='实际缺资料案例取得相关原文和日期；搜索失败有明确提示，费用可观察。',
            inaction='资料发现范围受限；若直接来源已覆盖需求，可以暂不投入。',worth='先评估；覆盖足够时可暂缓'))
    try:
        import dynamic_economy as eco
        snap=eco._CACHE.get('data')
        if snap:
            grouped={}
            for k,v in snap.get('field_provenance',{}).items():
                if v.get('status')!='live':grouped[k]=v
            if grouped:
                findings.append(finding('macro_provenance','已加载宏观数据仍有来源或时点待核验字段',grouped,'backend/dynamic_economy.py',
                    '逐字段区分回退、已获取待核验和实时来源，并检查是否被用于当前判断。','P1',
                    impact='未核验字段若参与增长或通胀判断，会降低结论可靠程度；回退数据尤其不能冒充当前值。',
                    cause='来源状态并非 live；各字段的真实原因见记录，不把所有待核验状态都当成接口失败。',
                    minimum='先核对参与当前判断的 GDP、CPI 原始发布期、发布日期与口径；回退值暂停生成当前判断。',
                    full='建立带发布日期和数据版本的宏观序列、驱动解释、预测修订与同期限回测。',
                    cost='来源状态检查无 AI 费用；维护各国数据接口和历史版本需要工时，数量未知。',
                    acceptance='当前看板逐项可回源，观测期与获取时间分开；待核验状态清楚展示，回退值不参与当前预测。',
                    inaction='可能把旧数据或不同统计口径解释为新的经济趋势。'))
    except Exception as exc:
        findings.append(finding('macro_inspect','宏观状态检查自身失败',{'exception':type(exc).__name__},'backend/dynamic_economy.py','先恢复诊断可观察性。','P1',
            impact='本轮无法判断宏观来源状态。',cause='检查过程异常，不能据此判定宏观数据本身错误。',minimum='在本地复现模块导入与缓存读取失败。',
            full='为数据加载与巡检增加独立状态与错误测试。',cost='本地复现不调用 AI，工时未知。',acceptance='同一异常可复现并修复，检查失败与数据失败分开显示。',inaction='宏观来源问题可能无法被本巡检发现。'))
    return findings

def inspect():
    if not LOCK.acquire(False):return {'status':'already_running'}
    try:
        findings=report_findings()+source_findings()
        import candidate_manager
        for item in candidate_manager.findings():
            findings.append(finding('recipe_'+item['recipe'],item['title'],{'matched_text':item['evidence'],'file':item['file']},item['file'],item['proposal'],'P3',
                impact=item['impact'],cause='正式源文件仍匹配旧文字。',minimum='使用已列明的精确文字替换配方生成差异。',
                full='更新文案后按实际页面核对导航和标签。',cost='固定文字替换、预览与验收不调用 AI；实际操作仍需用户查看。',
                acceptance='差异仅限声明文字，页面入口与标签符合实际。',inaction='文案或直接导航仍旧；通常不影响估值和研究计算。',category='engineering',worth='低优先级；先解决研究与数据问题'))
        for r in store.records('feedback')[:100]:
            if r['payload'].get('category') in ('数据错误','引用错误','操作失败','参数错误'):
                findings.append(finding('feedback_'+r['id'],'用户反馈：'+r['payload']['category'],{'feedback_id':r['id'],'text':r['payload'].get('text','')},'static/chat.js',
                    '先按用户描述复现，再判断改进范围。','P1',impact='用户已经遇到实际问题，具体影响仍需结合案例复现。',cause='尚未定位；不能把用户反馈直接当作技术根因。',
                    minimum='保留输入、页面和结果，复现一个最小案例。',full='修复根因并增加能发现同类失败的检查，提供同例前后对比。',
                    cost='复现与开发工时未知；规则验证无 AI 费用，若重新生成研究另计 tokens。',acceptance='用户原始案例可以再次运行，错误消失且相关功能可用。',inaction='相同问题可能继续影响用户使用。'))
        for r in store.records('forecast')[:100]:
            p=r['payload']; out=p.get('outcome')
            if out and out.get('abs_error',0)>p.get('error_tolerance',0):
                findings.append(finding('forecast_'+r['id'],'已冻结预测误差超过预设容忍',{'record_id':r['id'],'thesis':p.get('thesis'),'target_period':p.get('target_period'),'prediction':p.get('prediction'),'error_tolerance':p.get('error_tolerance'),'outcome':out},
                    'backend/research_ops.py','先归因再决定是否改模型，保留原始预测。','P1',impact='此案例未达到事先约定误差要求；单次失败尚不能证明整个模型失效。',
                    cause='需要区分数据修订、假设、参数与模型适用性；当前结果本身不能确定原因。',minimum='核对实际值版本和单位，再比较一个简单基准。',
                    full='按相同期限和真实可获得信息做多期误差、区间覆盖及基准比较，验证改动。',cost='已结算记录比较不调用 AI；历史版本采集与建模工时未知。',
                    acceptance='对照保持原预测不变，归因有证据；新方法在独立后续区间优于或明确未优于基准。',inaction='误差可能反复出现，用户无法区分偶然偏差与系统性问题。'))
            if not out and p.get('due_at'):
                try:
                    due=datetime.fromisoformat(p['due_at'])
                    if due.tzinfo is None:due=due.replace(tzinfo=timezone.utc)
                    if due<=datetime.now(timezone.utc):findings.append(finding('due_'+r['id'],'研究判断已到复核期',{'record_id':r['id'],'thesis':p.get('thesis'),'due_at':p['due_at'],'source':p.get('source')},
                        'backend/research_ops.py','取得对应期间实际值和版本后结算。','P1',impact='此判断尚未形成可检验的实际结果。',cause='到达冻结时约定的复核时间，未保存结算记录。',
                        minimum='打开冻结记录，核对原指标、期间和来源，取得同口径实际值。',full='按指标接入发布日期与版本档案，辅助提醒，结算仍保留证据。',
                        cost='提醒不调用 AI；核对实际来源需人工时间，尚未测定。',acceptance='结算对应原期间、原单位和明确数据版本；原预测保留。',inaction='系统无法判断研究是否兑现。'))
                except (ValueError,TypeError):pass
        macro_rows=store.records('macro_rolling_forecast')[:1]
        if macro_rows:
            snapshot=macro_rows[0]
            for series in snapshot['payload'].get('series',[]):
                inferior=[{'horizon':v.get('horizon'),'points':v.get('points'),'rmse_model':v.get('rmse_model'),'rmse_naive':v.get('rmse_naive')} for v in series.get('validation',[])
                          if isinstance(v.get('rmse_model'),(int,float)) and isinstance(v.get('rmse_naive'),(int,float)) and v['rmse_model']>v['rmse_naive']]
                if inferior:findings.append(finding('macro_baseline_'+str(series.get('id')),str(series.get('name') or series.get('id'))+'：现有回测未优于简单基准',
                    {'record_id':snapshot['id'],'model_version':snapshot['payload'].get('model_version'),'comparison':inferior},'backend/rolling_forecast.py','先检验简单基准是否更适合展示，避免复杂度掩盖误差。','P1',
                    impact='已保存样本中模型误差更大；样本少或使用修订序列时结论仍有限。',cause='此比较只表明误差排序；尚未证明是拟合、结构变化或数据口径造成。',
                    minimum='按相同目标期限核对输入、样本数和基准定义；考虑展示基准与模型并列。',full='使用可得历史版本做滚动留出评估，只有稳定改善时才增加模型复杂度。',
                    cost='现有结果比较不调用 AI；补齐历史数据版本与评估需要工时，未知。',acceptance='在相同样本和期限下可复算；若未改善，明确保留基准或暂停该预测，不把误差更大包装成升级。',
                    inaction='用户可能误以为复杂模型已经优于最简单的预测。',worth='优先复核；没有改善证据就不增加算法'))
        old={}
        for r in store.records('suggestion'):
            if r['payload'].get('key'):old.setdefault(r['payload']['key'],r)
        new=0;stamp=store.now();source_baseline=None
        seen=set()
        for f in findings:
            key=f['key'];seen.add(key)
            fingerprint=hashlib.sha256(json.dumps(f,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
            previous=old.get(key,{}).get('payload',{})
            changed=previous.get('fingerprint')!=fingerprint or previous.get('schema')!='idos-advice/2'
            if changed and source_baseline is None:source_baseline=baseline()
            p={**previous,**f,'schema':'idos-advice/2','fingerprint':fingerprint,'status':previous.get('status','待决定'),
               'first_seen':previous.get('first_seen') or stamp,'last_seen':stamp,'last_checked':stamp,'observation_status':'detected'}
            if changed:p.update(baseline=source_baseline,last_changed=stamp)
            if key in old:store.update_record(old[key]['id'],p)
            else:store.add_record('suggestion',p)
            if changed:new+=1
        for key,row in old.items():
            if key not in seen and row['payload'].get('schema')=='idos-advice/2':
                p={**row['payload'],'observation_status':'not_detected','last_checked':stamp}
                store.update_record(row['id'],p)
        # Advice mode intentionally ignores legacy auto_prepare=true; user decisions remain explicit.
        run={'at':stamp,'mode':'advice_first','checks':['最新保存报告的证据链、SWOT/TOWS、估值阻断与采集失败','搜索配置','已加载宏观字段状态','已保存滚动预测与基准比较','用户错误反馈','已结算预测误差','研究判断到期复核','文字工程配方'],
             'new_or_changed':new,'findings':len(findings),'candidates_prepared':[],'ai_calls':0,'error':None,
             'limits':'只检查已保存快照与已加载状态；不访问外部数据、不调用 AI、不自动准备或启用候选。未再检出不等于已解决，由用户复核。'}
        store.set_setting('last_inspection',run);store.audit('inspection','local',run)
        return run
    finally:LOCK.release()

async def scheduler():
    RUNTIME['running']=True
    try:
        while True:
            conf=store.setting('inspection',{'enabled':True,'minutes':60})
            last=store.setting('last_inspection') or {}
            due=datetime.fromisoformat(last['at'])+timedelta(minutes=conf['minutes']) if last.get('at') else datetime.now(timezone.utc)
            RUNTIME['next_run']=due.isoformat() if conf['enabled'] else None
            if conf['enabled'] and datetime.now(timezone.utc)>=due:
                try:
                    await asyncio.to_thread(inspect)
                    RUNTIME['next_run']=(datetime.now(timezone.utc)+timedelta(minutes=conf['minutes'])).isoformat()
                except Exception as e:store.set_setting('last_inspection',{'at':store.now(),'error':type(e).__name__})
            await asyncio.sleep(30)
    finally:RUNTIME.update(running=False,next_run=None)

def task_package(rid):
    row=next((r for r in store.records('suggestion') if r['id']==rid),None)
    if not row:raise ValueError('升级建议不存在')
    p=row['payload']
    return {'suggestion':p,'current_baseline':baseline(),'instruction':'在隔离工作区复现问题并生成候选版本。禁止覆盖正式数据库与配置。交付同案例对照、测试、独立端口预览、迁移和回滚方案。用户验收前不得切换正式版。不要读取或导出密钥。','candidate_requirements':['source_hash','config_hash（脱敏）','migration_hash','test_results','comparison','preview_url','rollback_plan'],'publish_available':False}


def suggestion_decision(rid,p):
    """Serialize with inspection so a concurrent refresh cannot lose a decision."""
    with LOCK:
        row=next((r for r in store.records('suggestion') if r['id']==rid),None)
        if not row:raise ValueError('建议不存在')
        row['payload'].update(status=p['decision'],user_note=str(p.get('note',''))[:2000],decision_at=store.now())
        store.update_record(rid,row['payload']);store.audit('user_decision',rid,p)
        return row['payload']

def _freeze_request(p):
    # Idempotency is input identity, not a change to the financial snapshot.
    clean={k:v for k,v in p.items() if k not in ('submission_id','outcome','frozen_at','snapshot_hash')}
    digest=hashlib.sha256(json.dumps(clean,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    submission=p.get('submission_id')
    if submission is not None:
        import re
        if not isinstance(submission,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}',submission):raise ValueError('提交标识格式无效')
    return ('client:'+submission if submission is not None else 'legacy:'+digest),digest,clean

def freeze(p):
    request_key,request_hash,p=_freeze_request(p)
    existing=store.forecast_request(request_key,request_hash)
    if existing:return existing
    for k in ('thesis','target_period','due_at','metric','source','model_version','evaluation','data_snapshot'):
        if not p.get(k):raise ValueError('缺少冻结字段：'+k)
    due=datetime.fromisoformat(p['due_at'])
    if due.tzinfo is None:due=due.replace(tzinfo=timezone.utc)
    if due<=datetime.now(timezone.utc):raise ValueError('复核日期必须在未来，不能事后登记预测')
    for key in ('prediction','error_tolerance'):
        v=p.get(key)
        if isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v) or (key=='error_tolerance' and v<0):raise ValueError('预测值及非负容忍误差必须为有限数值')
    p=dict(p);p.pop('outcome',None);p['frozen_at']=store.now();p['snapshot_hash']=hashlib.sha256(json.dumps(p,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return store.add_forecast_once(p,request_key,request_hash)


REPORT_FORECAST_LOCK=threading.Lock()

def freeze_report(p):
    from report_export import resolve
    if p.get('confirmed') is not True:raise ValueError('需确认指标、数值、复核时间和推翻条件后才能冻结')
    report=resolve(p.get('code'),p.get('version'))
    if not str(p.get('falsifier') or '').strip():raise ValueError('请填写论点推翻条件')
    if not str(p.get('unit') or '').strip():raise ValueError('请填写数值单位，避免百分比与金额混淆')
    forecast={k:p.get(k) for k in ('thesis','target_period','due_at','metric','source','evaluation','prediction','error_tolerance','falsifier','unit')}
    forecast.update(model_version=report['version'],report_code=report['company']['code'],
                    data_snapshot=report.get('snapshot') or {'company':report['company'],'report_version':report['version']})
    if 'submission_id' in p:forecast['submission_id']=p['submission_id']
    with REPORT_FORECAST_LOCK:
        request_key,request_hash,_=_freeze_request(forecast)
        existing_id=store.forecast_request(request_key,request_hash)
        if existing_id:return existing_id
        existing=[r for r in store.records('forecast') if r['payload'].get('report_code')==forecast['report_code'] and r['payload'].get('model_version')==report['version']]
        if len(existing)>=3:raise ValueError('每个报告版本最多冻结三个关键判断，请先跟踪现有判断')
        return freeze(forecast)

def settle(rid,p):
    row=next((r for r in store.records('forecast') if r['id']==rid),None)
    if not row:raise ValueError('预测不存在')
    original=row['payload']
    if original.get('outcome'):raise ValueError('已结算结果不能覆盖；请以独立复核记录补充修订')
    due=datetime.fromisoformat(original['due_at'])
    if due.tzinfo is None:due=due.replace(tzinfo=timezone.utc)
    if due>datetime.now(timezone.utc):raise ValueError('尚未到预先约定复核时间')
    actual=p.get('actual')
    if isinstance(actual,bool) or not isinstance(actual,(float,int)) or not math.isfinite(actual) or not p.get('source') or not p.get('vintage'):raise ValueError('实际值、来源及数据版本必填')
    updated={**original,'outcome':{**p,'settled_at':store.now(),'abs_error':abs(actual-original['prediction'])}}
    store.settle_forecast(rid,original,updated)
    return updated
