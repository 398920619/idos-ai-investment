from pathlib import Path
import hashlib,html,json,shutil
P=Path(__file__).resolve().parent
rows=json.loads((P/'browser-results.json').read_text());r={i+1:x for i,x in enumerate(rows)}
checks=[]
def check(title,condition,ids):
 assert condition,title
 checks.append({'title':title,'status':'通过','evidence':[f'case-{i:02d}.json'for i in ids]})
check('登录空凭据显示明确反馈','请输入用户名'in r[1]['alert'],[1])
check('登录弹窗反向Tab留在取消按钮',r[2]['inside']and r[2]['focused']=='取消',[2])
check('登录弹窗正向Tab回到用户名',r[3]['inside']and r[3]['id']=='authUser',[3])
check('Escape关闭并恢复登录入口焦点',not r[4]['open']and r[4]['focus']=='登录',[4])
check('注册模式仍可打开','注册账户'in r[5]['dialog'],[5])
check('腾讯行业与摘要的币种、汇率来源日期一致',all(s in r[6]['industry']and s in r[6]['summary']for s in ['CNY','HKD','1.176806','ECB','2026-10-28'])and'当前 PE 13.1'in r[6]['industry']and'未经核验换汇'not in r[6]['industry'],[6])
check('历史新闻以媒体来源显示，保留真实来源和原文','来源：证券时报网'in r[7]['news']and'来源类型：权威媒体'in r[7]['news'],[7])
check('空查询保留原模型结果与快照',r[8]['sameResult']and r[8]['samePack']and not r[8]['calculateDisabled']and'请输入公司'in r[8]['message'],[8])
check('回车空查询同样拦截且仍可计算',not r[9]['calculateDisabled']and'请输入公司'in r[9]['message'],[9])
check('损坏Word明确报错且显示上次结果','Word附件正文读取失败'in r[10]['snapshot']and'当前仍显示 腾讯控股'in r[10]['snapshot'],[10])
check('空白Word明确提示无正文','Word附件没有可提取正文'in r[11]['snapshot']and'当前仍显示 腾讯控股'in r[11]['snapshot'],[11])
check('纯表格Word重试成功','QA-table-only.docx'in r[12]['snapshot']and'估值已完成'in r[12]['snapshot']and'未能完成'not in r[12]['snapshot'],[12])
check('普通Word仍可分析，旧错误不残留','QA-valid.docx'in r[13]['snapshot']and'估值已完成'in r[13]['snapshot']and'未能完成'not in r[13]['snapshot'],[13])
check('空查询之后原公司可继续重算',not r[14]['calculateDisabled']and'模型可计算'in r[14]['status'],[14])
check('港股银行专用模型保持可用','建设银行 00939'in r[16]['summary']and'PB-ROE'in r[16]['summary']and'RIM'in r[16]['summary']and'1.176806'in r[16]['industry'],[16])
check('上一批重命名弹窗取消及焦点未回退',r[17]['dialogClosed']and r[17]['focused']=='重命名'and not r[17]['authOpen'],[17])
check('A股实时数据和模型可用',r[18]['mode']=='live'and not r[18]['calculateDisabled']and'6 项模型可计算'in r[18]['status']and'离线样例'not in r[18]['data'],[18])
check('最终768px表单标签对齐且无横向溢出',r[19]['width']==768 and not r[19]['overflow']and all(v['direction']=='column'and v['label']and 0<=v['left']<v['right']<=768 for v in r[19]['fields'].values())and all(r[7]['labels'].values()),[7,19])
(P/'checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2))
baseline=json.loads((P/'baseline.json').read_text());modified=[f for f,h in baseline.items()if not Path(f).exists()or hashlib.sha256(Path(f).read_bytes()).hexdigest()!=h]
critical=['idos_app/backend/valuation.py','idos_app/backend/unified_valuation.py','idos_app/backend/valuation_currency.py','idos_app/backend/hk_fx.py','idos_app/upgrade/engine.py','idos_app/upgrade/data_bridge.py','idos_app/backend/portfolio_risk.py']
intact={f:hashlib.sha256(Path(f).read_bytes()).hexdigest()==baseline[f]for f in critical};assert all(intact.values())
(P/'scope-integrity.json').write_text(json.dumps({'compared_files':len(baseline),'modified_existing_files':modified,'calculation_modules_unchanged':intact},ensure_ascii=False,indent=2))
for phase in ['before','after']:
 full=json.loads(Path(f'/tmp/idos-p2-20261029/{phase}-recompute.json').read_text());part={key:full[key]for key in ['research_pack_id','valuation','industry_valuation','industry']};(P/f'model-{phase}.json').write_text(json.dumps(part,ensure_ascii=False,indent=2))
(P/'logs').mkdir(exist_ok=True)
for name in ['frontend-tests.log','backend-tests.log','upgrade-tests.log','target-tests.log']:shutil.copy2(Path('/tmp/idos-p2-20261029')/name,P/'logs'/name)
summary={'fixed_issue_ids':['BUG-03','BUG-04','BUG-05','BUG-06','BUG-07','BUG-08'],'frontend_tests':306,'backend_tests':786,'upgrade_tests':28,'new_tests':17,'total_automated_tests':1120,'browser_checks':len(checks),'browser_checks_passed':len(checks),'browser_observations':len(rows)}
(P/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
H=html.escape;trs=''.join(f'<tr><td>{i+1}</td><td>{H(c["title"])}</td><td>{c["status"]}</td><td>'+ ' · '.join(f'<a href="{f}">{f}</a>'for f in c['evidence'])+'</td></tr>'for i,c in enumerate(checks))
css='body{background:#f4f7fc;color:#21324c;font:15px/1.7 system-ui;margin:0}main{max-width:1140px;margin:28px auto;padding:28px;background:#fff;border:1px solid #dce4f1;border-radius:18px}h1{font-size:28px}h2{margin-top:26px;font-size:21px}a{color:#2461eb}table{width:100%;border-collapse:collapse;font-size:13px}th,td{border:1px solid #dce4f1;padding:10px;vertical-align:top;text-align:left}th{background:#edf2fb}.note{padding:16px;border-left:4px solid #2461eb;background:#edf4ff}img{max-width:100%}details{margin:14px 0}@media(max-width:750px){main{margin:8px;padding:14px}.scroll{overflow:auto}}'
report=f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>IDOS P2修复与验证</title><style>{css}</style><main><h1>IDOS 剩余六组 P2 修复与验证</h1><p>2026-10-29 · 当前本地项目 · 未提交Git</p><p class="note">原报告 BUG-03～BUG-08 六组P2均已处理。优先修复Word附件、港股币种提示、来源误分类，并完成空查询、登录焦点与字段标签修复。<b>1,120项自动化测试通过，18项浏览器实操核验通过。</b>同一腾讯冻结快照的估值对象和各模型输出逐字段完全一致。</p><h2>修复内容</h2><table><tr><th>问题</th><th>修复后行为</th><th>范围与边界</th></tr><tr><td>BUG-03 损坏Word静默忽略</td><td>损坏Word返回明确错误，空白/只有图片的Word提示没有可提取正文。Word解析在取行情、生成快照前校验；有效文件只读取一次。支持正常正文与纯表格Word。</td><td>保留PDF/TXT原处理路径、18MB上限、补充文字上限及用户材料属性；没有OCR或自动把附件数字写入财务字段。浏览器用快速模式验证错误与更换文件重试；有效全文传入完整研究仅做了接口模拟验证。</td></tr><tr><td>BUG-04 港股币种提示不一致</td><td>行业卡复用当前快照经过核验的参考汇率，EPS先匹配报价币种再显示PE，并写明ECB来源及日期。已换汇的旧页面缓存不再显示相反提示，提示按原快照重算。</td><td>财报原值不变。估值引擎、公式、默认参数、同快照模型输出均未改变。缺可靠汇率不强行换算；PE-TTM独立标明接口口径，不能冒充已规范化年度盈利。</td></tr><tr><td>BUG-05 新闻来源误分类</td><td>媒体名称优先于券商关键字；国际/基金/研究所/Capital等泛词不再单独证明券商身份。证券时报网显示媒体来源。界面名称改为来源类型，不表示内容已核验。</td><td>旧自动新闻在读取视图中重分类，原新闻、用户录入标记和冻结报告不回写；数据记录与专家摘要共用修正规则。旧数据库行保持原样。</td></tr><tr><td>BUG-06 空查询清空结果</td><td>发送请求、递增状态版本和清空结果之前校验空输入。点击/回车都立即提示，保留原公司结果及快照，并可继续重算。</td><td>有效公司查询、默认加载、重算及数据来源模式保持。</td></tr><tr><td>BUG-07 登录弹窗焦点</td><td>增加对话框语义、用户名/密码标签；Tab双向限定于弹窗；Escape可关闭并恢复入口焦点，重新打开不保留旧错误。</td><td>认证接口、密码规则、Token流程不变；只实测打开、空凭据、取消和键盘，不创建或使用真实账号。</td></tr><tr><td>BUG-08 证据录入标签</td><td>类型、时间范围、两种日期、来源、指标名、数值及单位都有明确关联标签；字段按整体风格对齐，768px无横向溢出。</td><td>保留原字段ID、类型、步长及事件绑定，不给真实公司提交虚构观察。</td></tr></table><h2>数值和数据一致性</h2><p><a href="model-consistency.json">冻结快照对比</a>：同一腾讯快照、相同假设和模拟设置，修复前后P50均为582.72815；stock、valuation及industry_valuation完全相同。行业卡片的PE由无法展示变为13.1，仅修正币种单位匹配；它不是新增的估值模型或价格建议。<a href="model-before.json">修复前模型对象</a> · <a href="model-after.json">修复后模型对象</a></p><p>真实页面的行情随取数时点变化，分别保留页面时间；不把不同实时行情当作同快照数值改变。腾讯页面显示财报CNY、估值HKD、1 CNY=1.176806 HKD、ECB日期2026-10-28；港股建设银行仍可用PB-ROE、RIM等模型，A股贵州茅台实时模式仍有6项模型可计算。</p><p><a href="news-storage-consistency.json">新闻原文及存储一致性</a>：从原库只复制一条公开的腾讯/证券时报新闻到隔离库。展示修正为媒体，存储行及原始内容完全不变；并未编写一条假新闻来证明来源分类。</p><h2>实际页面核验</h2><div class="scroll"><table><tr><th>编号</th><th>核验</th><th>状态</th><th>证据</th></tr>{trs}</table></div><p>19条浏览器观察含一次旧窄屏样张；最终以case-19的标签布局为准，不将前后样张重复算独立通过项。</p><details><summary>腾讯行业币种提示</summary><img src="tencent-industry-currency.png" alt="腾讯行业卡与汇率来源日期"></details><details><summary>Word错误反馈</summary><img src="corrupt-word-feedback.png" alt="损坏Word明确报错并保留上次结果"></details><details><summary>最终窄屏标签排列</summary><img src="evidence-fields-768-final.png" alt="768px证据表单标签对齐"></details><h2>测试与改动范围</h2><ul><li>新增11项后端及6项前端回归。全量：<a href="logs/backend-tests.log">后端786</a>、<a href="logs/frontend-tests.log">前端306</a>、<a href="logs/upgrade-tests.log">升级28</a>，合计1120通过；<a href="logs/target-tests.log">附件/币种/分类针对性测试</a>。</li><li><a href="scope-integrity.json">改动范围核对</a>确认估值、汇率核验、模型引擎、默认数据桥接与组合风险计算模块未变。用户原有未提交修改保留，没有重置或提交Git。</li><li>8012正常服务已由原监督进程重新加载修复；配置、端口和既有记录保留。8027独立服务用于Word、公开新闻复现、实时港股与A股验证；样品只用于最初的空查询保留测试。附件标有QA且不含真实财务事实；未调用AI生成测试报告，未给真实财务填值。</li><li>固定自动化测试中的股票/汇率均是明确夹具，不是公开行情核验。无可靠汇率、坏Word完整模式、全文只传入一次等分支通过接口/单元模拟验证，不冒充浏览器实操。</li></ul><h2>仍有的限制与后续问题</h2><ul><li>腾讯历史普通股每股DCF及阿里部分模型的可靠资料缺口仍保留，未编数、未跨期回填。</li><li>诊断意见、长期记忆编辑等其他原生prompt入口，以及风险动态行的完整跨页草稿恢复，本轮未扩展处理。</li><li>冻结报告保留生成时的标记，旧报告不自动回写；来源类型修正不等于原新闻内容已独立证实。</li><li>真实登录成功/注册账户、完整AI报告及所有导出、其他浏览器/真机未在本轮重跑；原全量覆盖矩阵中的未测试项也未自动判为通过。不能把本批修复称为全部系统无问题。</li></ul><p><a href="checks.json">核验结论JSON</a> · <a href="browser-results.json">页面证据索引</a> · <a href="summary.json">测试统计</a></p></main></html>'''
(P/'report.html').write_text(report)
print(json.dumps(summary,ensure_ascii=False))
