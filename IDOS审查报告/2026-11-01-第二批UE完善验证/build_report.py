"""Assemble the verified round-two evidence; no application imports/writes."""
from pathlib import Path
from datetime import datetime
import html
import json

OUT=Path(__file__).resolve().parent
cases=json.loads((OUT/'browser-results.json').read_text())
compat=json.loads((OUT/'legacy-compatibility.json').read_text())
integrity=json.loads((OUT/'normal-record-integrity.json').read_text())
exports=json.loads((OUT/'export-checks.json').read_text())
assert len(cases)==27 and all(c['status']=='通过' for c in cases)
assert 'Ran 849 tests' in (OUT/'logs/backend-tests-isolated.log').read_text()
assert 'tests 434' in (OUT/'logs/frontend-tests.log').read_text()
assert 'Ran 28 tests' in (OUT/'logs/upgrade-tests.log').read_text()
summary={'date':'2026-11-01','scope':'第二批：三状态UE的成本、驱动与动态现金路径',
 'automated':{'backend':849,'frontend':434,'upgrade':28,'total':1311,'failed':0},
 'browser':{'total':27,'passed':27,'failed':0,'isolated_scenarios':21,'normal_service_scenarios':6},
 'ai_requests':0,'normal_data':integrity,'compatibility':compat,
 'remaining':['真实企业单位收入/成本、同期间经营驱动和月度现金参数仍需可靠来源，不从集团利润率代填。',
 '动态路径为用户逐月条件输入的现金近似，不是完整FCFF/IRR，不含月内收付峰值，也不保证融资或销量可实现。',
 '经营编辑仍需明确保存经营版本；新明细未新增跨刷新草稿机制。本轮刷新恢复验证针对已保存版本。',
 '页面图表尚未嵌入相同的Word/PDF图形；旧PDF字体的项目符号在部分阅读器仍有兼容问题。']}
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
e=lambda s:html.escape(str(s),quote=True)
rows=[]
for c in cases:
 env='日常8012 · 真实保存快照' if c['id'] in ['B20','B21','B22','B23','B24','B26'] else '隔离8042 · UE_TEST假设'
 links=' · '.join('<a href="'+e(p)+'">'+('截图' if p.endswith('.png') else '页面记录')+'</a>' for p in c['evidence'])
 rows.append('<tr><td>'+e(c['id'])+'</td><td>'+e(c['name'])+'<small>'+env+'</small></td><td class="pass">通过</td><td>'+e(c['actual'])+'</td><td>'+links+'</td></tr>')
code_links=''.join('<li><code>'+e(p)+'</code></li>' for p in compat['changed_existing_source_files']+compat['new_code_files'])
export_rows=''.join('<tr><td><a href="'+e(r['file'])+'">'+e(r['format'].upper())+'</a></td><td>'+str(len(r['checks']))+' 项内容检查通过</td><td>'+e(r['structure'])+'</td></tr>' for r in exports)
document='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>第二批 UE 完善与验证</title><style>
body{margin:0;background:#f5f7fc;color:#283c5d;font:15px/1.8 system-ui,sans-serif}main{max-width:1120px;margin:28px auto;padding:34px;background:white;border:1px solid #dce4f1;border-radius:16px}h1{font-size:26px}h2{font-size:20px;margin-top:30px;color:#355993}h3{font-size:17px}a{color:#416bc0}p,li{overflow-wrap:anywhere}.note{padding:15px 19px;background:#f1f5fd;border-left:3px solid #6386ce}.facts{display:flex;gap:12px;flex-wrap:wrap}.facts span{background:#edf3fc;padding:10px 18px;border-radius:8px}table{border-collapse:collapse;width:100%;font-size:13px}th,td{border:1px solid #dce4f1;padding:10px;text-align:left;vertical-align:top}th{background:#f1f5fc}small{display:block;color:#687b97}.pass{color:#307357}.table{overflow:auto}img{width:100%;border:1px solid #dce4f1;border-radius:10px}figure{margin:20px 0}figcaption{font-size:13px;color:#667b98}code{font-size:12px}.links{display:flex;gap:16px;flex-wrap:wrap}@media(max-width:700px){main{margin:0;padding:18px}table{min-width:760px}}@media print{main{border:0;margin:0;padding:0}tr{break-inside:avoid}}
</style><main><h1>第二批：三个 UE 模型的成本、经营驱动与动态现金路径</h1><p>2026-11-01 · 沿用蓝白界面；扩展可选研究底稿；原 UE / 估值计算公式与默认参数不改。</p>
<div class="facts"><span>1311 项自动化测试通过</span><span>27 项浏览器场景通过</span><span>AI 请求 0 次</span><span>正常研究记录改写 0 条</span></div>
<p class="note">所有带数字的新功能演示均为隔离 UE_TEST 假设测试，不是泡泡玛特或其他真实公司数据。8012 真实公司检查仅阅读保存快照或执行不保存的空输入预览；没有购买来源、调用 AI、提交 Git 或导入虚构数据。</p>
<h2>本批交付</h2><ol>
<li><strong>当前、盈亏平衡、终局/成熟分别建成本账。</strong>单位现金变动成本与期间现金固定费分列；逐项保留来源、日期、原文或假设。小计与原 UE 输入对账；未填不按零、未确认完整覆盖不把小计当全部成本。</li>
<li><strong>经营驱动底稿。</strong>零售客流×成交转化×营业天数、餐饮桌数×翻台×人数×天数、制造产能×利用率×良品率×天数。输出单位、期间与币种须一致；不把人次当订单，不把年度成本直接复制成月度成本。模板切换保留未启用模板输入。</li>
<li><strong>明确确认后才应用。</strong>新成本或驱动不会自动改写原 UE；独立勾选后最多应用交易量、单位变动成本和期间固定费。此时旧结果/导出失效、来源标为研究假设，必须重算；其他原参数不改变。</li>
<li><strong>逐月动态现金路径。</strong>逐月明确收入、现金成本、扩容经营费、现金税、维护/扩张资本支出、营运资金与融资。项目累计不含融资，现金余额含融资。展示期初/月末可见缺口及首次收回后再转负；不插值、不把缺数补成零、不跨缺月继续累计。</li>
<li><strong>图表与导出。</strong>完整且与原 UE 对账一致时才画现金经营成本利润瀑布；终局负利润如实保留。双线图区分现金余额与累计项目现金。表格支持窄屏及键盘横向滚动。HTML/Word/PDF带冻结输入、来源、口径与逐月表格。</li>
</ol><h2>实操中顺带修复的状态与展示问题</h2><ul>
<li>编辑已保存版本后，旧版选择框和提示仍冒称“已保存”：现在立即清空选中标识，并停止旧结果导出。</li>
<li>保存成功但目录刷新失败：现在保留实际保存的版本，明确提示“已保存、列表失败”，避免误报整个保存失败并引导重复保存。该失败边界通过隔离自动化验证，不冒充浏览器故障注入。</li>
<li>新增现金路径导出出现原始竖线、英文程序字典和预转义字符：改为连续表格和中文口径，渲染端统一转义。新增测试验证表格结构和转义安全，原计算值不变。</li>
<li>390 宽度下日期与金额被挤断：改为完整数值、容器内横向滚动；实际键盘右键已验证滚动生效。</li>
</ul><figure><img src="cost-bridge-isolated.png"><figcaption>隔离假设测试：收入 1000、变动现金成本 300、固定费 400、现金经营利润 300。仅验证公式、显示和操作，不是实际公司业绩。</figcaption></figure>
<figure><img src="cash-path-isolated.png"><figcaption>隔离假设测试：融资后现金为正，但累计项目现金为负；正现金余额不能被当作已回本。</figcaption></figure>
<h2>测试与兼容性边界</h2><ul>
<li>后端 849、前端 434、升级站 28，共 1311 项通过。最终样式修改后单独复跑前端 434 项通过；后端与升级站没有后续修改。</li>
<li>浏览器实际点击、输入、计算、明确应用、保存、切换版本、刷新、切公司、导出、窄屏与键盘共 27 项，27 通过；21 个隔离场景、6 个日常服务场景。</li>
<li>真实保存报告：泡泡玛特、腾讯、阿里、宁德时代、建设银行。银行订单 UE 不适用保护保留。旧阿里经营版本仍读冻结输入，不调用 AI、不重建历史结果。</li>
<li>303 个既有源文件按本轮开始时指纹核对，仅 6 个预期文件改变；新增 4 个专属文件。9 个受保护函数 AST 完全不变；1 个已有经营模型用前后引擎复算、摘要与完整底稿逐项一致。该检查不等于独立证明所有真实金融结论正确。</li>
<li>日常研究库 4825→4825：新增、删除、研究记录改写均为 0。原有服务启动检查刷新 58 条诊断建议（其中部分证据指纹更新），没有回滚这些正常诊断更新；报告和经营版本未改写。</li>
<li>日常 8012 /api/health 返回 200；隔离页面控制台错误 0。三种导出均由真实按钮下载，再检查公司、报告版本、经营版本、月份、数值及限制；Word 新现金表 4 行，HTML 同样 4 行。</li>
<li>PDF 共 15 页，新内容第 14–15 页用 macOS PDFKit 渲染检查。捆绑 Poppler 缺少 Adobe-GB1 资源，故未把其空字形结果误判成文件损坏；原 PDF 项目符号在部分阅读器有既有字体兼容问题。没有声称逐页核完旧附录或在 Microsoft Word 内实测编辑。</li>
</ul><div class="links"><a href="logs/backend-tests-isolated.log">后端日志</a><a href="logs/frontend-tests.log">前端日志</a><a href="logs/upgrade-tests.log">升级站日志</a><a href="legacy-compatibility.json">兼容性证据</a><a href="normal-record-integrity.json">正常数据完整性</a><a href="export-checks.json">导出检查</a></div>
<h2>浏览器覆盖矩阵</h2><p>以下为本批实际场景，并非全站所有入口的重新普查。脚本测试、浏览器实操与真实数据核验分别记录。</p><div class="table"><table><thead><tr><th>编号</th><th>入口/场景</th><th>结果</th><th>实际观察</th><th>证据</th></tr></thead><tbody>'''+''.join(rows)+'''</tbody></table></div>
<h2>下载内容核验</h2><p>以下仅为 UE_TEST 隔离演示附件，不用于投资研究或当作真实研报。页面图表未嵌入相同的导出图形，目前导出逐项数值、表格、公式与来源。</p><div class="table"><table><tr><th>格式</th><th>内容</th><th>结构</th></tr>'''+export_rows+'''</table></div><p><a href="exports/pdf-layout/final-page-14.png">PDF 新明细页</a> · <a href="exports/pdf-layout/final-page-15.png">PDF 现金表页</a></p>
<h2>剩余缺口与下一步</h2><ol>'''+''.join('<li>'+e(x)+'</li>' for x in summary['remaining'])+'''</ol><p>建议下一批先补经营草稿的公司/报告/期间隔离恢复，再改善图表导出和字体；真实单位数据只在能找到同业务、同期间、可引用原文时接入。不得以集团现金流、毛利率或最新年度回填单店/单客明细。</p>
<h2>本轮代码范围</h2><ul>'''+code_links+'''</ul><p>已有其他未提交更改保留。未提交或推送 Git。</p></main></html>'''
document=document.replace('<h2>本轮代码范围</h2>', '<p class="note">本地验证报告未在浏览器预览：浏览器策略拒绝 file 协议，未尝试绕过。报告 HTML 及其证据链接改作本地文件完整性核对；27 项应用页面实操均已在 http://127.0.0.1 的正常/隔离服务完成。</p><h2>本轮代码范围</h2>')
(OUT/'report.html').write_text(document)
print(json.dumps({'report':str(OUT/'report.html'),'tests':1311,'browser':len(cases)},ensure_ascii=False))
