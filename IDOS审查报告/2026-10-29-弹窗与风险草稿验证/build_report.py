from pathlib import Path
import json,hashlib,html,shutil,re,urllib.request
P=Path(__file__).resolve().parent;rows=json.loads((P/'browser-results.json').read_text());r={i+1:x for i,x in enumerate(rows)}
checks=[]
def check(i,ok):
 assert ok,(i,r[i]['name'])
 checks.append({'id':f'DR-{i:02d}','title':r[i]['name'],'status':'通过','scope':'仅打开及取消，不执行最终动作' if i in (10,11,16,32,33) else '见证据中的实际操作结果','evidence':f'case-{i:02d}.json'})
def field(i,key):return [x['value']for x in r[i]['fields']if x['field']==key]
check(1,not r[1]['open']and r[1]['focus']=='安排开发'and'待决定'in r[1]['card'])
for i,s in [(2,'安排开发'),(3,'继续修改'),(4,'暂缓'),(5,'拒绝'),(6,'确认已解决')]:check(i,s+' · 本轮仍检出'in r[i]['card'])
check(7,'QA取消不应保存'not in r[7]['text']and'QA隔离测试'in r[7]['text'])
check(8,'请填写记忆内容'in r[8]['dialog'])
check(9,'QA隔离编辑后第一行\n第二行'in r[9]['text'])
check(10,'无法恢复'in r[10]['dialog']and r[10]['focus']=='确认删除')
check(11,r[11]['text']==r[9]['text'])
check(12,'等待验收'in r[12]['card'])
for i,s in [(13,'继续修改'),(14,'暂缓'),(15,'拒绝')]:check(i,s+' · 准备于'in r[i]['card'])
check(16,'后续已有其他修改时会停止回滚'in r[16]['dialog'])
check(17,'请填写实际值'in r[17]['dialog'])
check(18,'0–5.00%'in r[18]['output'])
check(20,r[20]['sameFields']and r[20]['review']=='QA复盘隔离值，不能串入风险'and'重新计算'in r[20]['output'])
check(21,r[21]['sameFields']and field(21,'loss')==['20','','0','-12.5']and field(21,'weight')==['40',''])
check(22,'未知值不要当作零'in r[22]['notice']and'重新计算'in r[22]['output'])
check(23,'QA-RENAMED'in field(23,'code')and field(23,'loss')==['20','','0','-12.5'])
check(24,field(24,'weight')==['40']and len(field(24,'name'))==1)
check(25,r[25]['raw']=='{ QA invalid JSON'and field(25,'capital')==['1000000'])
check(26,r[26]['raw']=='{ QA invalid JSON'and r[26]['fields']==r[25]['fields']and r[26]['notice'])
check(27,r[27]['holdingRows']==0 and all(x==''for x in r[27]['fields']))
check(28,r[28]['other']=='HKD'and r[28]['original']=='CNY')
check(29,r[29]['output']==r[18]['output'])
check(30,'输入已保留'in r[30]['dialog']and not r[30]['disabled']and r[30]['value']=='QA隔离网络失败后保留\n重试仍只保存本机')
check(31,r[31]['dialogClosed']and r[30]['value']in r[31]['text'])
check(32,'删除后无法恢复'in r[32]['dialog'])
check(33,len(r[33]['sessions'])==1 and r[33]['focus']=='删除会话'and not r[33]['disabled'])
check(34,'QA本轮弹窗兼容'in r[34]['sessions'])
check(36,r[36]['inside']and r[36]['focus']=='确认保存')
check(37,r[37]['open']==0)
check(38,r[38]['viewport']==390 and 0<=r[38]['left']<r[38]['right']<=390 and not r[38]['pageOverflow']and r[38]['dialogScrollWidth']<=r[38]['dialogClientWidth'])
check(39,r[39]['width']==390 and not r[39]['overflow'])
check(40,r[40]['sameFields']and'原表单已保留'in r[40]['notice'])
check(41,r[41]['sameFields']and r[41]['raw']=='{"capital":123,"holdings":{}}')
check(42,r[42]['sameFields']and'重新计算'in r[42]['output'])
assert len(checks)==40
not_tested=['长期记忆最终删除','聊天会话最终删除','工程候选正式启用','工程候选实际回滚']
for i,title in enumerate(not_tested,1):checks.append({'id':f'LIMIT-{i}','title':title,'status':'未测试','scope':'不可恢复删除或正式文件操作；本轮不执行最终动作。通用弹窗提交与接口绑定另有自动化回归。','evidence':None})
(P/'checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2))
base=json.loads((P/'baseline.json').read_text());changed=[f for f,h in base.items()if hashlib.sha256(Path(f).read_bytes()).hexdigest()!=h];assert not any('/backend/'in f or '/upgrade/'in f for f in changed)
(P/'scope-integrity.json').write_text(json.dumps({'compared_sources':len(base),'changed_existing_sources':changed,'all_backend_and_upgrade_sources_unchanged':True,'test_file':'idos_app/static/tests/p1-input-state.test.cjs'},ensure_ascii=False,indent=2))
(P/'logs').mkdir(exist_ok=True)
for file in ['frontend-tests.log','backend-tests.log','upgrade-tests.log','server.log']:shutil.copy2(Path('/tmp/idos-dialog-risk-20261029')/file,P/'logs'/file)
front=(P/'logs/frontend-tests.log').read_text();back=(P/'logs/backend-tests.log').read_text();upgrade=(P/'logs/upgrade-tests.log').read_text();assert 'pass 320'in front and 'fail 0'in front and 'Ran 786 tests'in back and back.rstrip().endswith('OK')and'Ran 28 tests'in upgrade and upgrade.rstrip().endswith('OK')
health=json.load(urllib.request.urlopen('http://127.0.0.1:8012/api/health'))
studio=urllib.request.urlopen('http://127.0.0.1:8012/studio').read().decode();assert '20261029-dialog-risk-44'in studio
normal={'health':health,'static_asset_version':'20261029-dialog-risk-44','business_service_restarted':False,'note':'本轮仅前端代码变更，正常8012已提供新资源，旧页面需刷新。'}
(P/'normal-service.json').write_text(json.dumps(normal,ensure_ascii=False,indent=2))
summary={'automated_tests':1134,'frontend_tests':320,'backend_tests':786,'upgrade_tests':28,'new_regression_tests':14,'browser_observations':42,'browser_checks_passed':40,'not_tested_final_actions':4,'excluded_observations':{'19':'输入基线，不计独立通过','35':'浏览器全局尺寸设置未生效，仅桌面观察；以38的页面级390px核验为准'}}
(P/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
H=html.escape;trs=''.join('<tr><td>'+c['id']+'</td><td>'+H(c['title'])+'</td><td>'+c['status']+'</td><td>'+H(c['scope'])+'</td><td>'+(f'<a href="{c["evidence"]}">页面记录</a>'if c['evidence']else '本轮未执行')+'</td></tr>'for c in checks)
report=f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>IDOS 弹窗与风险草稿修复验证</title><style>body{{margin:0;background:#f4f7fc;color:#21324c;font:15px/1.7 system-ui}}main{{max-width:1120px;margin:28px auto;padding:28px;background:#fff;border:1px solid #dce4f1;border-radius:18px}}h1{{font-size:28px}}h2{{font-size:21px;margin-top:28px}}a{{color:#2461eb}}table{{width:100%;border-collapse:collapse;font-size:13px}}td,th{{border:1px solid #dce4f1;padding:10px;text-align:left;vertical-align:top}}th{{background:#edf2fb}}.note{{background:#edf4ff;border-left:4px solid #2461eb;padding:16px}}img{{max-width:100%}}details{{margin:16px 0}}.scroll{{overflow:auto}}@media(max-width:650px){{main{{margin:8px;padding:14px}}}}</style><main><h1>剩余弹窗入口与风险动态行草稿修复</h1><p>2026-10-29 · 当前本地工作区 · 未提交 Git</p><p class="note"><b>1,134项自动化测试通过，40项页面操作检查通过。</b>42条浏览器记录中，两条是输入基线/无效尺寸设置观察，不计独立通过。另有4项最终删除、启用或回滚动作未执行。<b>所有后端与模型引擎源码保持本轮开始时的字节内容。</b></p><h2>修复结果</h2><ul><li><b>剩余原生弹窗：</b>诊断意见的安排开发、继续修改、暂缓、拒绝、确认已解决，候选版本三类意见，长期记忆编辑/删除确认，工程回滚确认及聊天删除确认均使用既有页面弹窗。保持原接口、决定枚举、确认字段与候选版本指纹；没有新增自动启用或删除。</li><li><b>弹窗输入：</b>支持多行意见和原有多行记忆；必填检查、Tab双向焦点、Escape/取消、恢复入口焦点沿用共享组件。没有输入字段的确认框也能获得焦点；保存失败保留输入并允许重试，提交期间阻止重复操作。</li><li><b>风险动态草稿：</b>按标签页会话暂存基础字段、未完成持仓/情景、每条持仓的情景损失、原币种及高级JSON文本。跨页后退、前进往返、刷新后重建动态行；零值、负值、空白不混淆。移除行不会在恢复时复活；新增行不会继承已删行的压力值。</li><li><b>代码变化：</b>压力损失按持仓行身份保留，修改/暂时清空代码时不丢草稿；仍提示输入改变、要求手动重新计算。每股估值、风险公式、百分比转换和默认参数不变。</li><li><b>JSON导入保护：</b>保存高级JSON文本不会自动导入。语法错误或合法JSON中的错误对象/数组结构不会部分清空原表单；结构检查在修改输入前完成。正常JSON原导入路径和计算结果保留。</li><li><b>恢复边界：</b>草稿始终提示未核验，不自动进入已确认资料、数据库或计算；旧风险结果不随草稿恢复为当前结果。存储不可用时保留当前编辑并明确提示，坏草稿不替换表单。</li></ul><h2>实际页面核验矩阵</h2><div class="scroll"><table><tr><th>编号</th><th>项目</th><th>结论</th><th>范围</th><th>证据</th></tr>{trs}</table></div><details><summary>诊断多行意见弹窗</summary><img src="diagnosis-dialog.png" alt="诊断多行意见"></details><details><summary>隔离服务真实断连后的保存反馈</summary><img src="save-failure-retry.png" alt="输入保留与重试"></details><details><summary>390px多行弹窗与风险输入</summary><p>页面级尺寸检查为390px，弹窗横向18～372px，表单及页面无横向溢出。内嵌浏览器截图的显示缩放可能与页面逻辑尺寸不同，尺寸结论以case-38/39的实际DOM测量为准。</p><img src="memory-dialog-390-final.png" alt="390px弹窗"><img src="risk-draft-390.png" alt="390px风险表单"></details><h2>测试与数据说明</h2><ul><li>自动化新增14项针对性回归；<a href="logs/frontend-tests.log">前端320</a>、<a href="logs/backend-tests.log">后端786</a>、<a href="logs/upgrade-tests.log">升级模型28</a>，合计1134，均通过。后端/模型未改；共享弹窗与原P1/P2测试一并回归。</li><li>实际浏览器操作位于8028隔离环境。数据库、候选文件目录与候选源文件均独立；诊断意见、记忆、复盘均明确标QA，仅为操作夹具，不代表用户资料、真实公司财务或真实研究缺陷。没有读取个人资料文件或给真实公司补写任何财务数字。</li><li>原风险页面自带的“明确标注的虚构演示”显式计算结果与恢复后合法JSON再计算均为0–5.00%，结果文字逐字一致。此项只证明原演示路径保持，不是市场数据或风险模型正确性的独立金融核验。</li><li>通过停启8028自己的隔离进程实测请求断连、输入保留与重试；没有中断8012。存储拒绝/坏草稿、重复提交及最终删除接口绑定由独立自动化模拟验证，不冒充浏览器实操。</li><li><a href="isolated-records-audit.json">隔离记录与操作审计</a>包含五次诊断决定和三次候选意见；没有候选正式启用、回滚或真实记录删除。候选源文件仍是原始夹具。</li><li><a href="scope-integrity.json">范围核对</a>：前端与测试文件之外，所有后端和升级模型源码未改。用户本来已有的未提交修改保留。<a href="normal-service.json">正常8012检查</a>通过，新资源版本44已提供；旧页面刷新后生效，无须重启后端。</li></ul><h2>仍有的限制与后续问题</h2><ul><li>风险草稿保存在当前标签页会话，支持该会话内离页/刷新恢复，不承诺关闭标签页、清理存储或跨设备后恢复；需长期保留的完整输入仍应自行保存高级JSON。不同标签独立测试通过；浏览器“复制标签”可能按浏览器规则复制初始会话存储。</li><li>未冻结的研究复盘表单，普通刷新仍不恢复；后退时与风险输入隔离的原P1修复保持。本批只为风险编辑器增加草稿，不擅自冻结判断。</li><li>不完整的组合无法生成完整高级JSON时，需记录未填完的字段；存储被禁止的当前输入不会得到持久保存。此时页面会明确提示。</li><li>腾讯历史每股DCF、阿里部分模型仍保留原有可靠数据缺口；未编数或跨期回填。本轮未重测所有实时行情、AI完整报告、导出及真实登录流程。</li><li>最终删除、正式文件启用/回滚没有浏览器实操提交；这四项不能宣称完整通过。较早全量报告中的其他未测试项也没有在本轮自动变为通过。</li></ul><p><a href="checks.json">完整结论</a> · <a href="browser-results.json">浏览器观察</a> · <a href="summary.json">统计</a></p><p id="cleanup">隔离环境清理结果见后续清理记录。</p></main></html>'''
(P/'report.html').write_text(report);print(json.dumps(summary,ensure_ascii=False))
