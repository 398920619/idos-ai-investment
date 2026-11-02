import hashlib,html,json,sqlite3,subprocess,urllib.request
from pathlib import Path
OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[1];TMP=Path('/tmp/idos-popmart-stwo-20261030')
load=lambda n:json.loads((OUT/n).read_text())
verified=load('verified-result.json');cases=load('browser-results.json');sources=load('primary-source-verification.json');exports=load('export-checks.json')
before=load('source-before.json');changed=[p for p,h in before.items() if hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=h]
assert changed==['idos_app/backend/research_dossier.py','idos_app/backend/strategy_research.py']
assert len(cases)==17 and all(c['status']=='通过' for c in cases)
normal=sqlite3.connect(ROOT/'idos_app/upgrade/cache/research.sqlite3');normal.row_factory=sqlite3.Row
backup=sqlite3.connect(TMP/'normal-before-retaining-candidate.sqlite3');backup.row_factory=sqlite3.Row
old={r['id']:dict(r) for r in backup.execute('SELECT * FROM records')};current={r['id']:dict(r) for r in normal.execute('SELECT * FROM records')}
assert all(current[k]==v for k,v in old.items());assert len(old)==4805
health=urllib.request.urlopen('http://127.0.0.1:8012/api/health',timeout=15)
final={'old_records_preserved':len(old),'current_records':len(current),'new_record_count':len(current)-len(old),'health_http_status':health.status,'ai_requests_final':len(load('ai-request-audit.json')),'browser_passed':len(cases),'tests':{'backend':825,'frontend':419,'upgrade':28,'total':1272},'changed_existing_files':changed,'new_test_file':'idos_app/backend/tests/test_popmart_primary_evidence.py','financial_logic_and_defaults_unchanged':True,'semantic_and_quote_validation_unchanged':True,'ST':'一条有条件策略，执行效果未独立证实','WO':'未通过：公司对应品类需求与租赁投入效率传导仍缺依据','new_version':verified['new_version']}
assert final['ai_requests_final']==5
(OUT/'final-checks.json').write_text(json.dumps(final,ensure_ascii=False,indent=2))
esc=lambda x:html.escape(str(x));link=lambda f,label:f'<a href="{esc(f)}">{esc(label)}</a>'
source_rows=''.join(f'<tr><td>{esc(s["provider"])}</td><td>{link(s["url"],s["title"])}</td><td>{esc(s["published_at"])}</td><td>{esc(s["observation_period"])}</td><td>{esc(s["research_scope"])}<br>{esc(s["source_notice"])}</td></tr>' for s in sources)
case_rows=''.join(f'<tr><td>{c["id"]}</td><td>{esc(c["name"])}</td><td>{c["status"]}</td><td>{esc(c["actual"])}</td><td>'+ ' · '.join(link(e,'截图' if e.endswith('.png') else '页面记录') for e in c['evidence'])+'</td></tr>' for c in cases)
export_rows=''.join(f'<li>{link(e["file"],e["format"]+" 完整报告")}：公司、版本、ST/WO、Circana、OPSS通告号及173页定位均匹配；{e["bytes"]:,}字节'+(f'，{e["pdf_pages"]}页' if e['pdf_pages'] else '')+'。</li>' for e in exports)
body=f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>泡泡玛特 ST / WO 补证与验证结果</title><style>body{{font:16px/1.75 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;background:#f5f7fb;color:#202d48;margin:0}}main{{max-width:1180px;margin:32px auto;padding:32px;background:white;border:1px solid #dbe2ed;border-radius:16px}}h1,h2{{color:#273d75}}h1{{font-size:28px}}h2{{font-size:21px;margin-top:32px}}a{{color:#3556a8}}table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{border:1px solid #dbe2ed;padding:10px;vertical-align:top;overflow-wrap:anywhere}}th{{background:#eef2fa;text-align:left}}.card{{background:#f5f7fc;border:1px solid #dbe2ed;border-radius:12px;padding:18px;margin:18px 0}}.warn{{background:#fff8eb;border-color:#edcf93}}img{{max-width:100%;border:1px solid #dbe2ed;border-radius:10px}}code{{overflow-wrap:anywhere}}small{{color:#63718a}}</style><main>
<h1>泡泡玛特 ST / WO 补证与验证结果</h1><p>2026-10-30 · 09992 · 财务快照期间2025-12-31 · 保存版本 <code>{esc(verified['new_version'])}</code></p>
<div class="card"><b>ST：新增1条有条件策略。WO：仍未通过，保留证据缺口。</b><p>实际5次AI请求／授权上限8次。自动化1,272项通过，17项浏览器检查通过。这里的通过指功能和状态行为符合预期，不表示WO研究目标完成，也不表示策略收益已证实。</p></div>
<h2>本轮完成</h2><ol><li>先获取并核验三篇2025观察期的一手公开原文，再调用AI；区分发布时间、事件日期与观察期间。两篇Circana属于同一机构且样本重叠，不当成两次独立确认。</li><li>定向检索2025年报中海外维权段落，以及新材料的对应原文。引文保持连续匹配，未拼接、补写或扩大引用长度。</li><li>修复策略补证后资料覆盖和证据卡索引未同步的问题；原AI候选保留，另存派生索引更新版本，无追加AI请求。</li><li>日常8012服务已重启并实操验证；补充资料、版本切换、展开证据、刷新恢复及三种完整导出均有记录。</li></ol>
<h2>ST 的依据与边界</h2><p>公司2025年报披露海外品牌保护专职团队、本地运营协同和侵权分级处置，位于PDF物理第173页（印刷页172）。英国OPSS于2025-08-18公布的通告针对仿冒Labubu毛绒玩具。新ST以S6×T7为前提，把监管信息接入上述机制，设定处置记录、重复事件频次和失败条件。</p><p><b>通告对象是仿冒品，不能写成正版产品召回，也不能推定公司已经采取具体行动或产生收入损失。</b>团队存在不等于治理有效；策略执行、成本与效果仍待核验。2025年报的年度披露也不证明团队在当年8月通告发布时已存在。</p><p>{link('ST-reference-audit.json','两条前提的连续引文、来源与页码核对')} · {link('verified-result.json','冻结数据及最终策略结论')}</p>
<h2>WO 为什么仍不通过</h2><div class="card warn"><p>当前配对W3×O4不能成立：使用权资产增长可能是主动扩张，不能直接判为低效；美国玩具总体复苏不能直接传导到公司潮玩产品。原文同时指出Plush、Dolls为降幅较大的品类，反证没有被删除。</p><p>仍需：①目标市场中与公司具体产品分类一致的同期间需求证据；②对应市场的门店、租赁投入、销售或贡献数据及可比口径；③能够区分扩张与效率恶化的依据。缺少这些，不能推定把新资源转投美国就能提高单位租赁资产产出。</p><p>本轮没有为了补满栏目重试、修改核验门槛或将不可计算项改为零。研究目标2项：ST形成条件策略1项，WO仍阻塞1项。</p></div>
<h2>新增一手来源</h2><table><tr><th>机构</th><th>原文</th><th>发表日期</th><th>观察期／事件期</th><th>范围及限制</th></tr>{source_rows}</table><p>上述是公开统计／监管网页原文，不是付费数据库全文或个股研报全文。网页没有PDF页码，不编造页码；公司年报按原PDF定位。原有四份公开研报及历史观点保留，不能宣称全部继承观点都已更新为2025同业务证据。</p>
<h2>计算逻辑与既有数据保护</h2><p>本轮仅改动两个既有文件：research_dossier.py、strategy_research.py，新增9个补证相关测试。其余287个原文件哈希未变；财务来源、默认参数、计算公式和引用／语义核验规则未改。新候选的财务快照、估值、盈利质量及非策略章节与原版本逐项相同；原4,805条记录在本轮结束复查时仍完全一致。</p><p>原AI候选efdb5d8e24保留；索引更新子版本b46c1b4a2a保留父版本关系。日常补充资料操作只新增资料记录，没有改写历史报告。</p><p>{link('source-change-audit.json','代码范围审计')} · {link('material-index-refresh.json','索引同步与版本关系')} · {link('final-checks.json','结束核对')}</p>
<h2>测试结果与模型调用</h2><ul><li>后端825项、前端419项、估值升级模块28项，共1,272项，全部通过。隔离数据库运行，未用测试财务数据填入日常记录。</li><li>实际AI SDK请求5次：生成、复核、前提审查、TOWS、终审各一次。配置请求名deepseek-chat；服务端均返回deepseek-flash。未切换配置；只能确认返回标识，未独立证实底层模型身份。</li><li>17项真实浏览器检查均通过；腾讯与建设银行是已有报告的浏览回归，没有重新运行其全部模型。自动化检查、接口检查与浏览器证据分别记录。</li></ul><p>{link('logs/backend-tests-isolated.log','后端日志')} · {link('logs/frontend-tests.log','前端日志')} · {link('logs/upgrade-tests.log','估值日志')} · {link('ai-request-audit.json','5次实际调用审计')}</p>
<h2>实际操作覆盖与证据</h2><table><tr><th>编号</th><th>检查</th><th>状态</th><th>实际结果</th><th>证据</th></tr>{case_rows}</table>
<h2>导出检查</h2><ul>{export_rows}</ul><p>HTML内部锚点有效；Word结构和正文可解析；PDF正文可解析。未在原生Word中逐页打开排版，也未逐页视觉审阅40页PDF，不将这些未做的检查算作通过。</p><p>{link('export-checks.json','文件大小、哈希与内容检查')}</p>
<h2>剩余限制</h2><ul><li>WO的业务范围和经济传导缺口，仍是首要未解决项。</li><li>ST、既有SO和WT仍是条件性研究假设，不是效果已被独立证实的投资结论。</li><li>G12不含中国；美国属于G12子集。不能把零售样本或品类分类直接映射为公司全球收入、订单或份额。</li><li>CPSC候选正文读取返回403，未接入；既有TOP TOY 20-F来源返回403，公开网页搜索密钥未配置。没有绕过限制或把摘要当全文。固定公开研报目录也不代表全市场实时发现。</li><li>本轮没有追加实时行情或财报数据，沿用原研究快照；不构成对截至今日所有信息的完整研究。</li></ul><p>{link('unavailable-candidate.json','未接入候选及读取限制')} · {link('primary-source-verification.json','原文提取校验和范围')}</p>
<h2>最终日常页面</h2><img src="final-strategy.png" alt="8012泡泡玛特保存版本ST策略与前提入口"><p><small>截图为浏览器实操；研究结论仍保留缺口，不能以页面有文字或下载成功代替金融事实核验。</small></p></main></html>'''
(OUT/'report.html').write_text(body)
summary={**final,'remaining':['WO同品类、目标市场及租赁效率传导证据不足','策略执行效果未独立证实','CPSC及TOP TOY正文读取受限，搜索未配置'],'evidence_report':'report.html'}
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(final,ensure_ascii=False,indent=2))
