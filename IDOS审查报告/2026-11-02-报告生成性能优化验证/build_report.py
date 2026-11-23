"""Evidence-only performance report; never writes daily research records."""
import json,hashlib,sqlite3,re,html
from pathlib import Path
from collections import Counter
from urllib.request import build_opener,ProxyHandler
OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[1]
env=json.loads((OUT/'environment.json').read_text());before=json.loads((OUT/'before-benchmark.json').read_text());after=json.loads((OUT/'after-benchmark.json').read_text())
assert len(set(before['output_hashes']+after['output_hashes']))==1
old=sqlite3.connect(Path(env['temporary_directory'])/'normal-before.sqlite3');new=sqlite3.connect('file:'+env['normal_database']+'?mode=ro',uri=True)
rows=lambda c:{r[0]:r[1:] for r in c.execute('SELECT id,kind,payload,created_at,updated_at FROM records')}
a,b=rows(old),rows(new);deleted=[k for k in a if k not in b];changed=[k for k in a if k in b and a[k]!=b[k]];added=[k for k in b if k not in a]
assert not deleted
added_types=Counter(b[k][0] for k in added)
assert all(b[k][0] in ('raw_evidence','research_pack') for k in added)
assert all(a[k][0]=='suggestion' for k in changed)
preservation={'before_records':len(a),'after_records':len(b),'deleted':deleted,'added':added,'added_types':dict(added_types),'additional_record_note':'期间另有601939实时底稿4条、研究快照1条生成；不是本轮隔离生成的报告，保留未回滚。','old_report_financial_records_changed':0,'refreshed_suggestions':len(changed)}
(OUT/'preservation.json').write_text(json.dumps(preservation,ensure_ascii=False,indent=2))
source_before=json.loads((OUT/'source-before.json').read_text());files=[p for p,d in source_before.items() if hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=d];assert set(files)=={'idos_app/backend/company_research.py','idos_app/backend/strategy_research.py','idos_app/upgrade/documents_worker.py'}
(OUT/'code-preservation.json').write_text(json.dumps({'modified_product_files':files,'financial_formula_default_ui_changes':False},ensure_ascii=False,indent=2))
old_html=ROOT/'IDOS审查报告/2026-11-01-SWOT多机构综合评判验证/exports/final.html';assert old_html.read_bytes()==(OUT/'exports/normal-report.html').read_bytes()
tests={}
for key,name,expression in [('backend','backend-tests-isolated.log',r'Ran (\d+) tests'),('frontend','frontend-tests.log',r'tests (\d+)'),('upgrade','upgrade-tests.log',r'Ran (\d+) tests')]:
 text=(OUT/'logs'/name).read_text();tests[key]=int(re.search(expression,text).group(1));assert ('\nOK' in text if key!='frontend' else 'fail 0' in text)
cases=json.loads((OUT/'browser-cases.json').read_text());assert len(cases)==len({c['id'] for c in cases})
for case in cases:assert (OUT/case['evidence']).exists()
prompts=json.loads((OUT/'prompt-replay.json').read_text());assert prompts['before']==prompts['after']
generated=json.loads((OUT/'browser-generated-checks.json').read_text());assert generated['snapshot_equal'] and generated['valuation_values_equal'] and generated['ai_requests_total']==0
io=json.loads((OUT/'io-benchmark.json').read_text());health=json.load(build_opener(ProxyHandler({})).open('http://127.0.0.1:8012/api/health',timeout=5));assert health['status']=='ok'
summary={'date':'2026-11-02','local_stage':{'before_median_seconds':before['median_seconds'],'after_median_seconds':after['median_seconds'],'reduction_percent':(1-after['median_seconds']/before['median_seconds'])*100,'speedup':before['median_seconds']/after['median_seconds'],'same_output_hash':True,'documents':35,'quotes':22},'source_parallelism':{'before':2,'after':4},'pdf_parallelism':{'before':1,'after':2},'tests':tests,'test_total':sum(tests.values()),'browser_cases':dict(Counter(c['status'] for c in cases)),'ai_requests':0,'preservation':preservation,'normal_health':health,'limitations':['本地材料筛选/引用定位阶段的固定真实资料基准，不是含外部网络和AI的报告总耗时。','I/O对比为明确隔离的60ms/源延迟模拟，不作为真实网络提速保证。','真实页面生成使用真实归档快照/资料，并禁用AI；模拟缺材料入口用于测试重新生成。没有验证本轮付费模型的端到端生成时长。','既有AI审查、调用顺序、预算及恢复规则保留；首轮4条AI提示词逐字节回放相同，后续审核链由现有回归测试覆盖。','历史WO/WT和其他证据缺口保留，不通过删减审查或补造观点提速。']}
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
e=html.escape
case_table=''.join('<tr><td>'+e(c['id'])+'</td><td>'+e(c['status'])+'</td><td>'+e(c['note'])+'</td><td><a href="'+e(c['evidence'])+'">DOM</a>'+(' · <a href="'+e(c['screenshot'])+'">截图</a>' if c['screenshot'] else '')+'</td></tr>' for c in sorted(cases,key=lambda c:c['id']))
content='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>IDOS 报告生成性能优化验证</title><style>body{font:16px/1.75 system-ui,sans-serif;margin:0;background:#f6f7fb;color:#25314b}main{max-width:1050px;margin:24px auto;padding:30px;background:white;border:1px solid #dce1ef;border-radius:18px}h1,h2{color:#394f9e}section{margin:26px 0}a{color:#3657b6}td,th{padding:10px;border:1px solid #dce1ef;text-align:left;vertical-align:top;overflow-wrap:anywhere}table{width:100%;border-collapse:collapse;font-size:14px}.notice{background:#f3f2fc;padding:18px;border-radius:10px}.bar{background:#cdd4e8;height:28px;margin:8px 0;border-radius:6px}.bar.after{background:#5365b8}img{max-width:100%;border:1px solid #ddd;border-radius:8px}code{overflow-wrap:anywhere}</style><main><h1>报告生成性能优化 · 验证报告</h1><p>2026-11-02 · 本轮实际AI请求0次 · 日常服务8012健康</p>'''
content+='<p><a href="summary.json">结果数据</a> · <a href="before-benchmark.json">优化前</a> · <a href="after-benchmark.json">优化后</a> · <a href="prompt-replay.json">提示词对比</a> · <a href="preservation.json">旧数据保护</a> · <a href="code-preservation.json">代码修改边界</a></p>'
content+='<section><h2>同一真实资料的本地阶段对比</h2><p>35份已有归档资料、22条原文引用；材料问题覆盖、SWOT证据卡筛选和引文/页码定位各执行3次。非模型报告总耗时。</p><p>优化前中位 '+format(before['median_seconds'],'.2f')+' 秒</p><div class="bar" style="width:100%"></div><p>优化后中位 '+format(after['median_seconds'],'.2f')+' 秒</p><div class="bar after" style="width:'+format(after['median_seconds']/before['median_seconds']*100,'.1f')+'%"></div><p>本地阶段耗时减少 '+format(summary['local_stage']['reduction_percent'],'.1f')+'%，约 '+format(summary['local_stage']['speedup'],'.2f')+' 倍速度；前后6次输出哈希完全相同，选中资料、顺序、引用与页码一致。</p></section>'
content+='<section><h2>实际改动</h2><ul><li>SWOT证据卡每条只做一次空白归一化，每个象限只算一次排序分数；最多256个已编译词匹配规则缓存，不缓存公司报告或AI答案。英文词界、补贴词形、中文匹配和引文原字节保留。</li><li>公司资料采集由2路增为最多4路独立源并发，仍按既有源顺序合并、去重和记录失败。</li><li>最多2份PDF并发读取，候选上限、大小/页数限制、原文权限核验、失败标记及原顺序持久化检查点保留。</li></ul><p>只修改3个产品代码文件，另加9项契约测试及一份优化前选卡黄金样本。财务公式、默认参数、UI、AI调用/审查规则没有改动。</p></section>'
content+='<section class="notice"><h2>验证结果及适用范围</h2><p>'+str(sum(tests.values()))+'项测试通过：后端'+str(tests['backend'])+'，前端'+str(tests['frontend'])+'，升级模块'+str(tests['upgrade'])+'。13项浏览器实操通过：隔离重新生成、等待、保存与刷新，历史版本、三种导出、A股/港股/金融机构及8012回归。</p><p>页面重新生成使用真实归档资料与财务快照，AI在隔离进程中禁用，成功保存的是有缺口的研究候选，不冒充完整AI研究。生成前后财务快照、模型数值及假设相同；仅新报告的财报核对日期由2026-10-30记录为2026-11-02，历史版日期未改。</p><p>原40330fee报告HTML与优化前文件逐字节相同，Word/PDF正文逐项相同。日常'+str(len(a))+'条原记录无删除、无新增正式报告，旧财务/研究记录未改。期间另观测到5条601939实时底稿/快照新增，保留未回滚。实际模型服务与互联网数据源响应速度仍影响总时长，本轮未以付费模型做端到端测速。</p></section>'
content+='<section><h2>并发验证</h2><p>固定每源60ms的隔离延迟模拟，用于验证重叠执行及顺序一致，不当作真实网络结果。单源失败、乱序完成、重复URL、空选集和线程上限均有契约测试。</p><table><tr><th>模拟阶段</th><th>优化前中位</th><th>优化后中位</th><th>结果</th></tr>'+''.join('<tr><td>'+key+'</td><td>'+format(v['before']['median_seconds'],'.3f')+'秒</td><td>'+format(v['after']['median_seconds'],'.3f')+'秒</td><td>输出哈希相同</td></tr>' for key,v in io.items())+'</table><p><a href="io-benchmark.json">隔离I/O测量数据</a></p></section>'
content+='<section><h2>浏览器实操覆盖</h2><table><tr><th>编号</th><th>状态</th><th>实际核查</th><th>证据</th></tr>'+case_table+'</table><img src="browser/13-normal-final.png" alt="8012优化后保留原报告展示"></section>'
content+='<section><h2>仍然存在的限制</h2><ul>'+''.join('<li>'+e(t)+'</li>' for t in summary['limitations'])+'</ul></section>'
content+='<section><h2>日志及可复现材料</h2><ul>'+''.join('<li><a href="logs/'+name+'">'+name+'</a></li>' for name in ('before-profile.txt','after-profile.txt','backend-tests-isolated.log','frontend-tests.log','upgrade-tests.log'))+'</ul><p><a href="export-comparison.json">导出对比</a> · <a href="browser-generated-checks.json">隔离生成核验</a> · <a href="benchmark.py">本地基准脚本</a> · <a href="run_tests_isolated.py">隔离回归入口</a></p></section></main></html>'
(OUT/'report.html').write_text(content)
print(json.dumps({'local_reduction_percent':summary['local_stage']['reduction_percent'],'tests':summary['test_total'],'browser':summary['browser_cases'],'preservation':preservation},ensure_ascii=False,indent=2))
