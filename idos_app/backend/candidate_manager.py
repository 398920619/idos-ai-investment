"""Restricted local repair recipes with immutable preview, approval and rollback.

No model receives shell privileges. Only listed text substitutions may reach
production. Other suggestions remain developer tasks instead of fake upgrades.
"""
import hashlib
import html
import json
import re
import threading
from pathlib import Path
import local_store as store

APP=Path(__file__).resolve().parents[1]
ROOT=APP/'upgrade/cache/candidates'
LOCK=threading.RLock()
SCHEMA='idos-candidate/1'
RECIPES={
    'home_navigation': {'title':'首页常驻公司报告、全球政策和升级入口',
        'path':'upgrade/index.html','before':'<a href="/analysis">深度分析 ↗</a></nav>',
        'after':'<a href="/analysis">深度分析 ↗</a><a href="/reports">公司报告</a><a href="/policy">全球政策</a><a href="/studio#upgrades">巡检与升级</a></nav>',
        'reason':'首页旧 HTML 导航仍缺三个入口；即使共享脚本失败，也应保留可访问的直接链接。',
        'impact':'补齐首页直接入口；不改计算、公司事实或数据。'},
    'report_heading': {'title':'公司报告栏目名称与实际研究结构一致',
        'path':'static/index.html','before':'⑦ IDOS 五步分析报告','after':'⑦ 公司研究报告',
        'reason':'报告已包含管理层、竞争、财务、政策与反向估值，旧标题仍称五步报告。',
        'impact':'更新分析页栏目标题；不改计算、公司事实或数据。'},
    'master_count': {'title':'投资方法栏目人数与实际列表一致',
        'path':'static/index.html','before':'6 位投资大师','after':'投资方法参考库',
        'reason':'实际方法库超过六项，固定人数标题过期。',
        'impact':'移除过期人数；不新增或模拟真人意见。'},
}


def digest(data):return hashlib.sha256(data).hexdigest()


def policy():
    saved=store.setting('candidate_settings',{'auto_prepare':False,'max_per_run':2})
    settings={**saved,'auto_prepare':False}
    return {'available':True,'status':'建议优先 · 工程工具仅手动使用','mode':'advice_first','settings':settings,'legacy_auto_prepare':bool(saved.get('auto_prepare')),
            'recipes':[{'id':key,**{k:v for k,v in value.items() if k not in ('before','after')}} for key,value in RECIPES.items()],
            'ai_development_available':False,'token_usage':'规则巡检、固定修复、预览和验收不调用 AI；复杂代码开发仍交由 Codex，可能耗用 tokens。',
            'scope':'巡检仅提出问题和建议，不自动准备候选。列明的文字修补可手动准备，已有候选与验收历史保留；正式启用仍需你明确验收。'}


def catalog():
    rows=[]
    for row in store.records('candidate'):
        p=dict(row['payload'])
        if p.get('schema')!=SCHEMA:continue
        if p.get('status') in ('ready','changes_requested','deferred','rejected'):
            try:
                validate(p)
                change=p['changes'][0]
                if digest(source(change['path']).read_bytes())!=change['before_hash']:
                    p.update(status='stale',display_notice='正式文件已变，当前候选的旧验收失效。请准备新候选。')
            except (ValueError,OSError) as exc:p.update(status='invalid',display_notice=str(exc))
        rows.append({**row,'payload':p})
    return rows


def source(relative):
    allowed={r['path'] for r in RECIPES.values()}
    if relative not in allowed:raise ValueError('文件不在本执行器授权范围')
    target=(APP/relative).resolve()
    if APP.resolve() not in target.parents or target.is_symlink():raise ValueError('文件路径无效')
    return target


def folder(rid):
    if not re.fullmatch(r'[a-f0-9]{32}',rid or ''):raise ValueError('候选标识无效')
    target=ROOT/rid
    if target.resolve().parent!=ROOT.resolve():raise ValueError('候选目录无效')
    return target


def record(rid):
    row=next((r for r in store.records('candidate') if r['id']==rid),None)
    if not row:raise ValueError('候选不存在')
    if row['payload'].get('schema')!=SCHEMA:raise ValueError('旧候选格式不支持启用')
    return row


def persist(candidate,action,event):
    with store.connection() as db:
        count=db.execute("UPDATE records SET payload=?,updated_at=? WHERE id=? AND kind='candidate'",
                         (json.dumps(candidate,ensure_ascii=False),store.now(),candidate['id'])).rowcount
        if count!=1:raise ValueError('候选记录已不存在')
        db.execute('INSERT INTO audit(action,target,payload,created_at) VALUES(?,?,?,?)',
                   (action,candidate['id'],json.dumps(event,ensure_ascii=False),store.now()))


def manifest_hash(payload):
    stable={k:payload[k] for k in ('schema','recipe','changes','validation','comparison','limitations','rollback_plan')}
    return digest(json.dumps(stable,ensure_ascii=False,sort_keys=True).encode())


def findings():
    result=[]
    for key,recipe in RECIPES.items():
        content=source(recipe['path']).read_text(encoding='utf-8')
        if recipe['before'] in content:
            result.append({'recipe':key,'title':recipe['title'],'evidence':recipe['before'],
                           'file':recipe['path'],'proposal':recipe['after'],'impact':recipe['impact']})
    return result


def validate(payload):
    recipe=RECIPES.get(payload.get('recipe'))
    if not recipe:raise ValueError('修复配方不存在')
    if len(payload.get('changes',[]))!=1:raise ValueError('修复只允许一个已声明文件')
    change=payload['changes'][0]
    if change.get('path')!=recipe['path']:raise ValueError('候选越出配方范围')
    root=folder(payload['id'])
    before=(root/'before.txt').read_bytes();after=(root/'after.txt').read_bytes()
    if digest(before)!=change['before_hash'] or digest(after)!=change['after_hash']:raise ValueError('候选内容已变，需重新生成并验收')
    text=before.decode('utf-8')
    expected=text.replace(recipe['before'],recipe['after']).encode('utf-8')
    if after!=expected or after==before:raise ValueError('候选不是受限配方的精确修改')
    if manifest_hash(payload)!=payload['manifest_hash']:raise ValueError('验收材料已变，需重新生成并验收')
    return before,after


def prepare(recipe_id,suggestion_id=None):
    with LOCK:
        recipe=RECIPES.get(recipe_id)
        if not recipe:raise ValueError('此问题尚无受限修复配方，请导出 Codex 开发任务')
        before=source(recipe['path']).read_bytes()
        text=before.decode('utf-8')
        if recipe['before'] not in text:raise ValueError('当前版本已没有此问题，不能重复修复')
        after=text.replace(recipe['before'],recipe['after']).encode('utf-8')
        if '<html' not in text.lower() or '</html>' not in text.lower() or text.count('<script')!=after.decode('utf-8').count('<script'):
            raise ValueError('候选 HTML 结构检查未通过')
        for row in store.records('candidate'):
            p=row['payload']
            if p.get('recipe')==recipe_id and p.get('changes',[{}])[0].get('before_hash')==digest(before) and p.get('status') in ('ready','changes_requested','deferred'):
                validate(p);return {**p,'reused':True}
        p={'schema':SCHEMA,'recipe':recipe_id,'title':recipe['title'],'status':'preparing','created_at':store.now(),
           'suggestion_id':suggestion_id,'changes':[{'path':recipe['path'],'before_hash':digest(before),'after_hash':digest(after)}],
           'comparison':{'before':recipe['before'],'after':recipe['after'],'reason':recipe['reason'],'impact':recipe['impact']},
           'validation':{'passed':True,'checks':['仅修改声明文件','仅执行已列明字符串替换','其余源文件字节保留','HTML 基本结构保持']},
           'limitations':['只修正文案一致性，不代表研究观点或估值已改善','未授权修改模型、接口、数据库和任何其他文件'],
           'rollback_plan':'保存修改前文件；仅当前文件仍等于本候选启用结果时恢复，避免覆盖后续修改。'}
        rid=store.add_record('candidate',p);p['id']=rid
        dest=folder(rid);dest.mkdir(parents=True,exist_ok=False)
        (dest/'before.txt').write_bytes(before);(dest/'after.txt').write_bytes(after)
        p['manifest_hash']=manifest_hash(p);p['preview_url']='/api/studio/candidates/'+rid+'/preview'
        p['status']='ready';validate(p)
        store.update_record(rid,p);store.audit('candidate_prepared',rid,{'manifest_hash':p['manifest_hash'],'recipe':recipe_id})
        return p


def automatic_prepare():
    settings=policy()['settings']
    if not settings['auto_prepare']:return []
    results=[]
    for f in findings()[:settings['max_per_run']]:
        try:results.append({'id':prepare(f['recipe'])['id'],'recipe':f['recipe'],'status':'ready'})
        except (ValueError,OSError) as exc:results.append({'recipe':f['recipe'],'status':'failed','reason':str(exc)})
    return results


def decision(rid,p):
    with LOCK:
        row=record(rid);candidate=row['payload'];choice=p.get('decision')
        if candidate['status'] in ('enabled','rolled_back'):raise ValueError('该版本已结束验收，请查看启用或回滚记录')
        if choice not in ('验收通过，正式启用','继续修改','暂缓','拒绝'):raise ValueError('验收选项无效')
        if p.get('manifest_hash')!=candidate['manifest_hash']:raise ValueError('必须验收当前候选的完整指纹')
        validate(candidate)
        if choice=='验收通过，正式启用':
            before,after=validate(candidate);target=source(candidate['changes'][0]['path'])
            if digest(target.read_bytes())!=digest(before):raise ValueError('正式文件已经改变；旧验收已失效，请重新准备候选')
            # Explicit user action is bound to a verified immutable manifest.
            temp=target.with_name(target.name+'.candidate-tmp')
            temp.write_bytes(after);temp.replace(target)
            if target.read_bytes()!=after:
                target.write_bytes(before);raise ValueError('启用校验失败，已恢复原文件')
            candidate.update(status='enabled',approved_at=store.now(),approved_by='local_user',enabled_at=store.now(),
                             approved_manifest_hash=candidate['manifest_hash'],health={'passed':True,'check':'文件字节与验收版本一致；文案修复不需服务重启'})
        else:candidate['status']={'继续修改':'changes_requested','暂缓':'deferred','拒绝':'rejected'}[choice]
        candidate['user_note']=str(p.get('note') or '')[:2000]
        try:
            persist(candidate,'candidate_decision',{'decision':choice,'manifest_hash':candidate['manifest_hash'],'actor':'local_user','note':candidate['user_note']})
        except Exception:
            if choice=='验收通过，正式启用':target.write_bytes(before)
            raise
        return candidate


def rollback(rid,p):
    with LOCK:
        candidate=record(rid)['payload']
        if candidate['status']!='enabled':raise ValueError('只有已启用候选可以回滚')
        if p.get('manifest_hash')!=candidate['manifest_hash']:raise ValueError('回滚版本指纹不匹配')
        before,after=validate(candidate);target=source(candidate['changes'][0]['path'])
        if target.read_bytes()!=after:raise ValueError('正式文件已有后续修改，停止回滚以避免覆盖；请交由 Codex 合并恢复')
        temp=target.with_name(target.name+'.rollback-tmp');temp.write_bytes(before);temp.replace(target)
        candidate.update(status='rolled_back',rolled_back_at=store.now(),rollback_health={'passed':target.read_bytes()==before})
        try:persist(candidate,'candidate_rollback',{'manifest_hash':candidate['manifest_hash'],'actor':'local_user'})
        except Exception:
            target.write_bytes(after)
            raise
        return candidate


def preview(rid):
    p=record(rid)['payload'];before,after=validate(p)
    c=p['comparison']
    state='该候选已启用；可回到验收中心查看启用记录与回滚。' if p['status']=='enabled' else '正式版文件尚未切换。此页展示真实候选的修改与核对记录。'
    before=c['before'];after=c['after']
    if p['recipe']=='home_navigation':
        before='首页仅有雷达、估值与深度分析的直接入口'
        after='首页增加公司报告、全球政策、巡检与升级的直接入口'
    # Static review only: no scripts, live API writes or embedded remote content.
    return '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>IDOS 候选验收</title><style>body{font:17px/1.8 system-ui;max-width:900px;margin:40px auto;padding:20px;background:#f5f7fc;color:#243551}section{background:white;padding:24px;border:1px solid #dfe5f1;border-radius:16px;margin:20px 0}code{overflow-wrap:anywhere}</style><h1>'+html.escape(p['title'])+'</h1><p>'+html.escape(state)+'</p><section><h2>原版本</h2><p>'+html.escape(before)+'</p><h2>候选版本</h2><p>'+html.escape(after)+'</p><p>'+html.escape(c['reason'])+'</p></section><section><p>'+html.escape(c['impact'])+'</p><p>验证：'+html.escape('；'.join(p['validation']['checks']))+'</p><p>回滚：'+html.escape(p['rollback_plan'])+'</p><p>候选指纹：<code>'+p['manifest_hash']+'</code></p></section><a href="/studio#upgrades">返回验收中心</a></html>'
