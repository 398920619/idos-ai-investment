from pathlib import Path
import html,json,shutil
P=Path(__file__).resolve().parent;r={i+1:x for i,x in enumerate(json.loads((P/'browser-results.json').read_text()))};checks=[]
def check(i,ok):
 assert ok,(i,r[i]['name']);checks.append({'id':f'RV-{i:02d}','title':r[i]['name'],'status':'通过','evidence':f'case-{i:02d}.json'})
def empty(i):return all(v==''for v in r[i]['fields'].values())
check(2,r[2]['sameFields']and r[2]['fields']['fPrediction']=='-0.25'and r[2]['fields']['fTolerance']=='0'and'\n'in r[2]['fields']['fSnapshot'])
check(4,r[4]['sameFields']and not r[4]['records']and'未核验'in r[4]['status'])
check(5,r[5]['sameFields']and r[5]['risk']==['DEMO-B','DEMO-A','QA-RISK-ISOLATED'])
check(6,empty(6)and not r[6]['records'])
check(7,r[7]['a']=='QA隔离复盘流程：不是投资预测'and r[7]['b']=='QA独立标签B：不覆盖A')
check(8,'预测值与容忍误差必填'in r[8]['notice']and not r[8]['records'])
check(9,'缺少冻结字段：source'in r[9]['notice']and r[9]['fields']['fSource']==''and'未冻结草稿'in r[9]['status'])
check(10,r[10]['fields']==r[9]['fields']and not r[10]['records'])
check(11,'复核日期必须在未来'in r[11]['notice']and not r[11]['records'])
check(12,r[12]['fields']==r[3]['fields']and r[12]['buttonEnabled']and'fetch'in r[12]['notice'])
check(13,r[13]['sameFields']and not r[13]['records'])
check(14,'已手动冻结为独立记录'in r[14]['status']and'不代表数据已核验'in r[14]['status']and'已冻结'in r[14]['records'])
check(15,empty(15)and'未恢复为未冻结草稿'in r[15]['status']and r[15]['records']==r[14]['records'])
check(16,r[16]['fields']['fPrediction']=='-2'and r[16]['records']==r[15]['records']and'已恢复未冻结草稿'in r[16]['status'])
check(17,empty(17)and r[17]['risk']==r[5]['risk']and r[17]['records']==r[15]['records'])
check(18,r[18]['fields']['fPrediction']=='-3'and'当前输入仍是未冻结草稿'in r[18]['status']and'QA请求中旧版本'in r[18]['records']and'QA请求中修改的新草稿'not in r[18]['records'])
check(19,r[19]['fields']==r[18]['fields']and r[19]['records']==r[18]['records']and'已恢复未冻结草稿'in r[19]['status'])
check(20,'研究判断已冻结，但列表刷新失败'in r[20]['notice']and'勿重复冻结'in r[20]['notice']and'本次输入已手动冻结'in r[20]['status'])
check(21,empty(21)and r[21]['records'].count('已冻结，复核时间')==3 and'未恢复为未冻结草稿'in r[21]['status'])
assert len(checks)==19
(P/'checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2))
(P/'logs').mkdir(exist_ok=True)
for name in ['frontend-tests.log','backend-tests.log','upgrade-tests.log','server.log']:shutil.copy2(Path('/tmp/idos-review-draft-20261029')/name,P/'logs'/name)
f=(P/'logs/frontend-tests.log').read_text();b=(P/'logs/backend-tests.log').read_text();u=(P/'logs/upgrade-tests.log').read_text();assert 'pass 340'in f and'fail 0'in f and'Ran 786 tests'in b and b.rstrip().endswith('OK')and'Ran 28 tests'in u and u.rstrip().endswith('OK')
summary={'automated_tests':1154,'frontend':340,'backend':786,'upgrade':28,'new_regression_tests':20,'browser_observations':21,'browser_checks':19,'passed':19,'failed':0,'blocked':0,'excluded_baseline_observations':[1,3],'browser_test_date':'2026-10-29','final_check_date':'2026-10-30'}
(P/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
audit=P/'final-isolated-freeze-audit.json';a=json.loads(audit.read_text());a['successful_manual_submissions']=a.pop('manual_submissions',a.get('successful_manual_submissions'));audit.write_text(json.dumps(a,ensure_ascii=False,indent=2))
H=html.escape;trs=''.join(f'<tr><td>{c["id"]}</td><td>{H(c["title"])}</td><td>{c["status"]}</td><td><a href="{c["evidence"]}">页面记录</a></td></tr>'for c in checks)
report=f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>IDOS 未冻结复盘草稿修复验证</title><style>body{{margin:0;background:#f4f7fc;color:#21324c;font:15px/1.7 system-ui}}main{{max-width:1100px;margin:28px auto;background:#fff;border:1px solid #dce4f1;border-radius:18px;padding:28px}}h1{{font-size:28px}}h2{{font-size:21px;margin-top:28px}}a{{color:#2461eb}}table{{width:100%;border-collapse:collapse;font-size:13px}}td,th{{padding:10px;border:1px solid #dce4f1;text-align:left;vertical-align:top}}th{{background:#edf2fb}}.note{{background:#edf4ff;padding:16px;border-left:4px solid #2461eb}}img{{max-width:100%}}.scroll{{overflow:auto}}@media(max-width:650px){{main{{margin:8px;padding:14px}}}}</style><main><h1>未冻结复盘表单草稿修复与验证</h1><p>浏览器实操：2026-10-29 · 收尾复核：2026-10-30 · 本地项目，未提交Git</p><p class="note"><b>1,154项自动化测试通过，19项浏览器检查通过。</b>恢复覆盖全部10个字段；草稿始终标为未冻结、未核验。恢复操作没有产生冻结记录，只有明确点击按钮且后端校验通过才保存。计算公式、默认参数、后端及既有风险草稿实现均未改。</p><h2>本轮修复</h2><ul><li><b>刷新恢复：</b>按当前标签页会话保存论点、指标、目标期、复核日期、预测值、容忍误差、来源、模型版本、评价标准及多行快照。保留未填完的字段、空白、零值、负值和原始文本，不给未知字段补默认值。</li><li><b>状态隔离：</b>使用独立草稿键，不混入组合风险、公司补充字段或另一标签页的草稿。草稿不会自动发请求、进入计算或冻结，也不会标成已核验。</li><li><b>成功/失败分离：</b>请求失败时保留草稿，刷新后仍能恢复。冻结成功后保留本页现有字段，但写入不含输入值的提交标记；下次恢复时不把成功提交的输入重新当成未冻结草稿。正式冻结记录保留在原记录列表中。</li><li><b>并发编辑保护：</b>点击冻结时捕获发送时输入；请求等待期间继续修改的内容另存为新草稿，不会被旧请求成功回调清除。原冻结记录仍采用发送时输入。</li><li><b>列表刷新失败：</b>若冻结成功、随后列表读取失败，准确提示“已冻结，但列表刷新失败”，提醒先刷新查看，避免误以为保存失败而重复提交。</li><li><b>异常保护：</b>存储禁止、坏格式或不兼容草稿不会替换当前输入；明确提醒复制内容。写入失败时保留当前页的新输入，后退恢复不会用旧草稿覆盖它。全部字段清空后，草稿被清除而不影响风险输入。</li></ul><h2>实际页面结果</h2><div class="scroll"><table><tr><th>编号</th><th>项目</th><th>状态</th><th>证据</th></tr>{trs}</table></div><p>21条观察中case-01与case-03是输入基线，不重复算独立通过项。其余19项均有具体预期与证据，失败0，阻塞0；这只是本批范围，不等于全系统重测。</p><h2>恢复画面</h2><img src="review-draft-final.png" alt="已恢复未冻结、未核验草稿，多行快照及零值保留"><details><summary>隔离服务断连后的保留状态</summary><img src="freeze-failed-draft-kept.png" alt="失败后保留复盘输入"></details><h2>测试、审计与改动范围</h2><ul><li>新增20项回归。<a href="logs/frontend-tests.log">前端340</a>、<a href="logs/backend-tests.log">后端786</a>、<a href="logs/upgrade-tests.log">升级模型28</a>全部通过，总计1154；语法检查与差异格式检查通过。</li><li><a href="scope-integrity.json">源码范围核对</a>：只改studio页面与冻结按钮的草稿状态衔接，新增独立review-draft脚本及测试。所有后端、升级引擎与风险编辑器保持本轮开始时的内容，原来已有的工作区修改保留。</li><li>冻结请求字段、日期边界23:59:59+08:00、数值转换、必填及未来日期规则均保留。页面实际验证了零值可冻结、缺来源与过去日期被原校验拒绝。</li><li><a href="before-manual-freeze-audit.json">手动冻结前审计</a>：刷新、返回、草稿保存均未产生记录或freeze审计。<a href="first-manual-freeze-audit.json">第一次成功提交</a>与<a href="final-isolated-freeze-audit.json">最终隔离审计</a>分别核对；总计3次成功手动冻结，对应3条记录。提交期间的新草稿未写入旧记录。</li><li>所有浏览器写入均在8029隔离环境完成，使用标注QA的计数、来源和快照，不代表真实预测、财务资料或已核验数据。正常8012的研究记录未参与测试写入；没有调用AI生成、读取个人资料或修改真实公司数据。</li><li>真实断连由停启自己的8029验证；提交延迟和列表503由<a href="run_isolated.py">隔离启动器</a>的专用故障开关模拟，未改业务服务器。存储拒绝/坏草稿、写入失败保护和编辑后回退原值等边界由自动化模拟覆盖，未冒充真实浏览器操作。</li><li><a href="service-check.json">正常8012健康及资源检查</a>通过，新资源版本46与当前文件一致，旧页面刷新后生效。8029隔离服务已停止。本轮无需重启正常后端。</li></ul><h2>剩余限制</h2><ul><li>复盘草稿和风险草稿一样，仅在当前标签页会话内暂存；关闭标签、清理浏览器存储、跨设备不保证恢复。浏览器复制标签可能复制初始会话存储，后续编辑仍独立。</li><li>浏览器存储完全不可用时，不能承诺刷新后恢复；页面会明确提示复制输入。没有静默改用服务器保存、长期记忆或已冻结记录。</li><li>如提交已到服务器但成功响应丢失，原冻结接口没有本轮新增的跨请求去重；遇到网络不确定时应先刷新核对记录，不要连续重提。本轮测试了明确断连失败和已成功但列表失败，两者没有冒充响应丢失已解决。</li><li>腾讯历史每股DCF、阿里部分模型的可靠资料缺口保持原状；本轮未重新覆盖所有金融模型、实时数据、AI完整报告、登录和导出。不能据本次通过宣称系统已无其他问题。</li></ul><p><a href="checks.json">覆盖结论</a> · <a href="browser-results.json">全部页面观察</a> · <a href="summary.json">统计</a></p></main></html>'''
(P/'report.html').write_text(report);print(json.dumps(summary,ensure_ascii=False))
