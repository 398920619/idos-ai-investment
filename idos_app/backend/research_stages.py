"""Durable, explicitly resumed research stages. Cached outputs are not verification."""
import copy
import hashlib
import json
import threading
import local_store as store

_locks = {}
_guard = threading.Lock()


def restore_run(run_id):
    with store.connection() as c:
        row=c.execute("SELECT payload FROM records WHERE id=? AND kind='research_run'",(run_id,)).fetchone()
    if not row:raise ValueError('未找到可恢复的研究任务')
    return json.loads(row['payload'])


def research_task_kind(saved):
    """Older strategy tasks are identifiable by their frozen source version."""
    inferred='strategy_repair' if saved.get('strategy_source_version') else 'company_report'
    kind=saved.get('task_kind',inferred)
    if kind not in ('company_report','strategy_repair') or kind!=inferred:
        raise ValueError('研究任务类型与冻结记录不一致，请重新生成任务')
    return kind


class Run:
    def __init__(self,pack,collection,run_id=None,*,task_kind='company_report'):
        if task_kind not in ('company_report','strategy_repair'):raise ValueError('研究任务类型无效')
        if run_id:
            self.data=restore_run(run_id)
            if self.data['pack']['id']!=pack['id'] or self.data['code']!=pack['stock']['code']:
                raise ValueError('研究任务不属于当前公司或快照')
            if self.data.get('pipeline')!='evidence/5':raise ValueError('旧任务需使用新流程重新生成，不能跨规则恢复')
            if research_task_kind(self.data)!=task_kind:raise ValueError('研究任务类型不匹配，不能跨流程恢复')
            self.id=run_id
        else:
            self.data={'code':pack['stock']['code'],'pack':copy.deepcopy(pack),'collection':copy.deepcopy(collection),
                       'pipeline':'evidence/5','task_kind':task_kind,'stages':{},'created_at':store.now()}
            self.id=store.add_record('research_run',self.data)
        if 'request_log' not in self.data:
            self.data['request_log']=[{'key':k,'requests':s.get('result',{}).get('requests',0),'at':s.get('updated_at'),'restored_from_stage':True}
                                      for k,s in self.data.get('stages',{}).items() if s.get('result',{}).get('requests',0)]
        with _guard:self.lock=_locks.setdefault(self.id,threading.Lock())

    def save(self):
        with store.connection() as c:
            c.execute("UPDATE records SET payload=?,updated_at=? WHERE id=? AND kind='research_run'",
                (json.dumps(self.data,ensure_ascii=False,allow_nan=False),store.now(),self.id))

    def call(self,key,label,system,user,validator,*,max_requests=None):
        import ai_client
        fingerprint=hashlib.sha256((system+'\n'+user).encode()).hexdigest()
        old=self.data['stages'].get(key,{})
        if old.get('status')=='complete' and old.get('fingerprint')==fingerprint:
            old['reused']=True
            self.save()
            return copy.deepcopy(old['result'])
        if old:
            self.data.setdefault('stage_history',{}).setdefault(key,[]).append(copy.deepcopy(old))
        self.data['stages'][key]={'key':key,'label':label,'status':'running','fingerprint':fingerprint,'updated_at':store.now()}
        if key.startswith('strategy_'):
            # Archived source cards contain public material only. Bound both
            # prompts for later reproduction without logging credentials.
            self.data['stages'][key]['request_context']={
                'system':system[:60000],'user':user[:180000],
                'system_truncated':len(system)>60000,'user_truncated':len(user)>180000}
        self.save()
        limit=self.data.get('request_limit')
        used=self.data.get('requests_this_run',0)
        if limit is not None and used>=limit:
            self.data['stages'][key].update(status='failed',reason='本轮 AI 请求预算用尽，等待手动恢复')
            self.save()
            return {'output':None,'reason':'本轮 AI 请求预算用尽，等待手动恢复','requests':0,'budget_exhausted':True}
        if limit is not None:max_requests=min(max_requests or limit,max(0,limit-used))
        try:
            options={'max_requests':max_requests} if max_requests is not None else {}
            if key.startswith('strategy_'):options['include_raw']=True
            result=ai_client.structured_chat(system,user,validator,**options)
        except Exception as exc:result={'output':None,'reason':'研究步骤异常：'+type(exc).__name__}
        self.data['requests_this_run']=used+result.get('requests',0)
        if result.get('requests',0):self.data['request_log'].append({'key':key,'requests':result['requests'],'at':store.now(),
                                                                   'provider':result.get('provider'),'returned_output':result.get('output') is not None})
        stage=self.data['stages'][key]
        stage.update(status='complete' if result.get('output') is not None else 'failed',
                     reason=result.get('reason',''),result=result,updated_at=store.now(),reused=False)
        self.save()
        return result

    def incomplete(self,key,reason):
        """A valid empty response is not a successful substantive review."""
        stage=self.data['stages'].get(key)
        if stage:
            stage.update(status='needs_review',reason=reason)
            self.save()

    def metadata(self):
        stages=[{k:v for k,v in s.items() if k not in ('result','fingerprint','request_context','validation_diagnostics')} for s in self.data['stages'].values()]
        return {'research_run_id':self.id,'task_kind':research_task_kind(self.data),'stages':stages,'can_resume':any(s['status'] in ('failed','running','needs_review') for s in stages),
                'ai_requests_this_run':self.data.get('requests_this_run',0),'ai_requests_total':sum(x.get('requests',0) for x in self.data.get('request_log',[])),
                'request_limit':self.data.get('request_limit')}
