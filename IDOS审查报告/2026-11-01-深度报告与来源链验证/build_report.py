from pathlib import Path
from html import escape as e
import json
OUT=Path(__file__).resolve().parent
cases=json.loads((OUT/'browser-results.json').read_text());keep=json.loads((OUT/'preservation-checks.json').read_text());catalog=json.loads((OUT.parents[1]/'idos_app/backend/data/popmart_depth_2025.json').read_text())
assert len(cases)==26 and len({c['id'] for c in cases})==26
for c in cases:
 for name in c['evidence']:assert (OUT/name).is_file(),name
version=keep['version'];url='http://127.0.0.1:8012/analysis?tab=report&code=09992&version='+version+'#report-core'
remaining=[
 {'priority':'P2','issue':'PDF敏感性对照表仍以Markdown文本显示','impact':'数据和参数一致，但PDF的敏感性表不如Word表格易读。既有排版行为，本轮没有改动PDF渲染器。','evidence':'pdf-final-render/page-19.png'},
 {'priority':'证据缺口','issue':'WO、WT仍未通过原有核验','impact':'保留6/8类已有论点；新增原文定位不等于策略推论成立，本轮没有降低门槛或重跑AI。','evidence':'D20-dom.txt'},
 {'priority':'资料更新','issue':'2026中报财务衔接、后续实际分红与资本配置回报尚未在本批完整补齐','impact':'财务与估值保持原2025年度快照；2026Q3只作为单列期间的未审计经营观察。应另建经过完整核对的财务新快照。','evidence':'preservation-checks.json'},
 {'priority':'来源扩展','issue':'自动发现最新全市场报告及更多公司的行业专属资料尚未实现','impact':'本轮对4份已知公开券商全文作实际网络与指纹检查；不是全市场实时扫描，不保证渠道永久可用。深度资料包仅适配09992/2025年度/CNY，其他公司入口禁用。','evidence':'D02-dom.txt'},
 {'priority':'资料缺口','issue':'同口径同行成交价、客户批次留存、CAC/LTV、门店加权营业期、成熟店现金成本仍缺可靠披露','impact':'不能由年末门店数与全年收入硬算单店UE，不能把年度复购率当跨年留存；付费或受限国际机构研报未接入。','evidence':'D11-dom.txt'}]
summary={'date':'2026-11-01','scope':'报告深度、完整阅读和出处链；不是全站全功能重测','version':version,'url':url,'new_observations':21,'chapter_observations_before':sum(keep['chapters_before'].values()),'chapter_observations_after':sum(keep['chapters_after'].values()),'automated':{'backend':879,'frontend':454,'upgrade':28,'passed':1361,'failed':0},'browser':{'actual':26,'passed':26,'failed':0,'blocked':0},'ai_requests':0,'remaining':remaining,'financial_snapshot_unchanged':True,'valuation_unchanged':True,'source_documents_used_by_new_pack':len(catalog['sources']),'live_broker_pdfs_checked':4}
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
rows=''.join('<tr><td>'+e(c['id'])+'</td><td>'+e(c['name'])+'</td><td>'+e(c['status'])+'</td><td>'+e(c['actual'])+'</td><td>'+' · '.join('<a href="'+e(x)+'">'+e(x)+'</a>' for x in c['evidence'])+'</td></tr>' for c in cases)
chapters=''.join('<tr><td>'+e(key)+'</td><td>'+str(n)+'</td><td>'+str(keep['chapters_after'][key])+'</td></tr>' for key,n in keep['chapters_before'].items())
sources=''.join('<tr><td>'+e(s['provider'] or '')+'</td><td><a href="'+e(s['url'])+'">'+e(s['title'])+'</a></td><td>'+e(s['published_at'])+'</td><td class="hash">'+e(digest)+'</td></tr>' for digest,s in catalog['sources'].items())
issues=''.join('<tr><td>'+e(r['priority'])+'</td><td>'+e(r['issue'])+'</td><td>'+e(r['impact'])+'</td><td><a href="'+e(r['evidence'])+'">证据</a></td></tr>' for r in remaining)
html='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>IDOS 深度报告与来源链验证</title><style>body{margin:0;background:#f5f7fc;color:#172238;font:16px/1.75 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}main{max-width:1180px;margin:30px auto;padding:28px;background:white;border:1px solid #dde3f1;border-radius:16px}h1{font-size:29px}h2{font-size:22px;margin-top:32px}a{color:#345ebc;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%;font-size:14px}th,td{border:1px solid #e0e5ef;padding:10px;text-align:left;vertical-align:top}th{background:#f0f4fb}.scroll{overflow:auto}img{max-width:100%;border:1px solid #e0e5ef}.hash{word-break:break-all;font-size:12px}.note{color:#5e6e87}code{overflow-wrap:anywhere}@media(max-width:800px){main{padding:16px;margin:10px}table{min-width:660px}}</style><main><h1>IDOS 深度报告与来源链验证</h1><p>2026年11月1日。本轮完成报告阅读深度、来源定位及泡泡玛特资料补充。新增观察不等于研究推论已经证实；原有计算和已保存研究保留。</p>'''
html+='<p><a href="'+e(url)+'">打开日常8012新版报告</a> · <a href="summary.json">机器可读摘要</a></p>'
html+='<h2>本轮结果</h2><p>新增21项有原PDF指纹、连续摘录和页码的观察，章节材料从24条增至45条。原文出处与论点邻近展示，发布日期、观察期间、原币金额单位、PDF页和印刷页分别标明。正文优先显示3条完整材料，其余可展开，去掉服务端每章4条截断。</p><p>2026Q3经营更新来自2026年10月27日公司在港交所发布的两页公告，早于基础快照2026年10月30日时点；同比比较2026Q3与2025Q3，未审计，不作为全年业绩、不直接年化。2025年报、2024/2025历史机构报告的时期单列，未把历史预测写成当前共识。</p>'
html+='<p><strong>1361项自动化测试通过</strong>：后端879、前端454、升级模块28。测试数据库独立。<strong>26项浏览器实际操作记录通过</strong>，含原文链接、新旧版切换、刷新、重复补充、3种主文下载、完整HTML下载、800像素窗口及A股/港股/金融机构的保存报告读取。D03—D23含迭代候选与兼容检查，最终中文数值版另由D24—D26覆盖。本轮AI请求为0；提示词的调整只作自动化验证，没有声称已重新生成并核验AI结论。</p>'
html+='<h2>财务、版本和存储保护</h2><p>财务snapshot、valuation逐项相等；原有研究记录未改、未删除。本地记录4825→4827，增加2份可追溯候选（迭代版与定稿版）；同内容重复操作共用同一版本和审计。服务重启刷新58条既有suggestion系统诊断记录，未把这58条描述为“全部存储均未变化”。本轮8个既有源码文件有变化，另新增来源目录、来源补充/检查模块和对应测试；之前未提交的更改保留。</p><p><a href="preservation-checks.json">完整保护核对</a> · <a href="verify_preservation.py">可复核脚本</a> · <a href="source-before.json">开始时源码指纹</a></p>'
html+='<div class="scroll"><table><tr><th>章节</th><th>原材料数</th><th>新材料数</th></tr>'+chapters+'</table></div>'
html+='<h2>本批新增观察使用的全文</h2><p>下表5份来源用于新增观察。另有信达全文保留于基础版本，公开研报渠道检查共4份/85页。年报共370页、文字提取368页，未宣称所有页均已逐页人工研究；新增引用窗口逐项与原PDF实际页核对。PDF可读取、指纹一致不等于机构观点正确。</p><div class="scroll"><table><tr><th>机构</th><th>原文</th><th>发布日</th><th>SHA-256</th></tr>'+sources+'</table></div>'
html+='<h2>浏览器实际操作矩阵</h2><p>均为真实浏览器点击/切换/下载，接口和自动化测试另列。隔离8043使用日常库的副本并禁止AI及无关写操作；正常8012通过实际按钮保存一个迭代候选和一个定稿候选；旧版保留。</p><div class="scroll"><table><tr><th>ID</th><th>项目</th><th>状态</th><th>实际结果</th><th>截图/DOM</th></tr>'+rows+'</table></div>'
html+='<h2>导出与渲染检查</h2><p>真实下载主文HTML/PDF/Word和完整HTML；检查公司、版本、基础版本、21项补充声明、来源/日期、页码、原币单位、WO/WT缺口及原估值字段。主文PDF23页、定稿Word经LibreOffice渲染33页；全页缩略图检查，未见明显缺字或截断，并保留图片供复核。未在Microsoft Word原生应用操作，未声称所有字号细节已逐页100%人工审阅。PDF敏感性表的文本排版问题单列如下。</p><p><a href="export-checks.json">主文内容检查</a> · <a href="export-full-checks.json">完整HTML检查</a> · <a href="downloads.json">实际下载记录</a> · <a href="logs/word-final-render.log">Word渲染日志</a></p>'
html+='<h2>剩余问题及范围限制</h2><div class="scroll"><table><tr><th>优先级</th><th>问题</th><th>影响和下一步</th><th>证据</th></tr>'+issues+'</table></div>'
html+='<h2>测试日志</h2><p><a href="logs/backend-tests-isolated.log">后端879</a> · <a href="logs/frontend-tests.log">前端454</a> · <a href="logs/upgrade-tests.log">升级28</a> · <a href="run_tests_isolated.py">隔离回归入口</a></p><h2>实际页面</h2><img src="final-desktop.png" alt="正常8012新版报告正文"><p class="note">未购买研报或订阅，未发送资料给外部模型，未修改财务公式、默认参数或更新行情；原有未通过核验的策略继续保留缺口。</p></main></html>'
(OUT/'report.html').write_text(html)
print('Wrote report.html; 26 browser checks; 1361 automated; 21 new observations; 24→45 chapter items; 0 AI')
