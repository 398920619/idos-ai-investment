import html,json
from pathlib import Path
from bs4 import BeautifulSoup
OUT=Path(__file__).resolve().parent
load=lambda f:json.loads((OUT/f).read_text())
r=load('final-checks.json');cases=load('browser-results.json');exports=load('export-checks.json');metrics=load('layout-metrics.json')
assert len(cases)==20 and all(c['status']=='通过' for c in cases)
esc=lambda x:html.escape(str(x));link=lambda p,t:f'<a href="{esc(p)}">{esc(t)}</a>'
rows=''.join('<tr><td>'+c['id']+'</td><td>'+esc(c['name'])+'</td><td>'+('隔离布局' if int(c['id'][1:])<=5 else '日常8012页面')+'</td><td>通过</td><td>'+esc(c['actual'])+'</td><td>'+' · '.join(link(e,'截图' if e.endswith('.png') else '页面记录') for e in c['evidence'])+'</td></tr>' for c in cases)
body=f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>第一批展示修复与验证 · 2026-11-01</title><style>body{{margin:0;background:#f5f7fb;color:#23324d;font:16px/1.8 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}}main{{max-width:1150px;margin:30px auto;padding:30px;background:white;border:1px solid #dce3ef;border-radius:16px}}h1,h2{{color:#304b86}}h1{{font-size:28px}}h2{{font-size:21px;margin-top:30px}}a{{color:#355bb2}}table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{border:1px solid #dce3ef;padding:10px;vertical-align:top;overflow-wrap:anywhere}}th{{background:#edf2fb;text-align:left}}img{{max-width:100%;border:1px solid #dce3ef;border-radius:10px}}.note{{background:#eff4fc;padding:16px;border-radius:12px}}.warn{{background:#fff7e9;padding:16px;border-radius:12px}}code{{overflow-wrap:anywhere}}.table{{overflow-x:auto}}</style><main>
<h1>第一批展示修复与验证</h1><p>2026-11-01 · IDOS · 论点遮挡、今年预测、数据口径、新旧保存版本比较</p>
<p class="note"><b>本批四项已实现并验证。</b>自动化1,287项通过；浏览器20项通过（隔离生产渲染器布局5项、日常页面15项）；实际AI请求0次。原4,825条研究记录全部未变，新增研究记录0条。日常8012服务健康检查200。</p>
<h2>修复结果</h2><table><tr><th>项目</th><th>问题与修复</th><th>验证范围</th></tr>
<tr><td>论点遮挡</td><td>旧版支持/反方的长Markdown宽表缺乏完整宽度约束。修复表格、长代码及公式容器；内容留在本卡，表格可横向滚动并可用方向键操作；逐条论点与针对性质询的映射保持不变。</td><td>1440桌面及390窄屏，长标题、长来源、长原文、宽表与结构化配对。布局占位文字明确标注为隔离测试，非公司财务。</td></tr>
<tr><td>今年预测</td><td>增加常驻当年摘要：GDP一至四季度与全年，CPI一至十二月与全年。保存观察、本机统计条件预测、机构参照、来源日期及缺口分别标注。浏览器上海日期确定当年；不复制上年数据、不平均季度凑全年。</td><td>中国GDP、美国CPI、国家/指标切换、原历史能力检验和窄屏。所有显示值均读取已有数据；未重新核验外部预测准确性。</td></tr>
<tr><td>数据口径</td><td>报告直接显示金额币种及其声明/回退依据、行情币种、每股估值、财报期间、数据时点和单位限制；未记录财报币种时不将模型币种冒充原币。UE提示现金成本、现金近似与静态回本的边界。</td><td>泡泡玛特、腾讯和建设银行保存报告；旧版恢复与刷新；不改变任何换算、估值或UE公式。</td></tr>
<tr><td>版本差异</td><td>新增显式只读比较：选择当前与对照版本，展示八类数量、措辞新增/不再列出、期间/币种/时点与保存底稿差异。缺类提醒清晰可见；空版本拒绝，未找到版本不默认最新。</td><td>真实500f0df472与b46c1b4a2a/e9c3fbcfd2；单版本禁用；跨公司清理。迟到响应、修改对照、失败重试由独立自动化测试覆盖。</td></tr></table>
<h2>遮挡复现与边界证据</h2><p>使用修复前原样式和相同生产渲染器，隔离样例中的表格右界为 {metrics['before']['tableRight']}px，已越过反方左界 {metrics['before']['bearLeft']}px。修复后表格右界为 {metrics['after']['tableRight']}px，与支持卡片边界一致；多余宽度在表格内滚动，不再侵入反方。</p><p>{link('layout-before.png','修复前截图')} · {link('layout-after.png','修复后截图')} · {link('layout-metrics.json','实际DOM边界')}</p>
<h2>真实版本比较应怎样理解</h2><p>当前500f0df472为6/8类，所选旧版b46c1b4a2a为7/8类，当前不再列出WT。两版数据时点与保存底稿也不同，因此不能仅凭条数给研究质量排名。界面明确提示：新增不等于成立，不再列出不等于被证伪；措辞修改可能同时计为新增和不再列出。底稿比较含元数据，底稿不同不等于计算值必然改变。不合并论点，不自动替换当前报告。</p><img src="final-comparison.png" alt="日常服务版本比较与WT缺类提醒">
<h2>今年预测实际展示</h2><p>新增摘要直接列出当年季度或月份、年度统计对照与机构参照，均标明已有结果状态。它没有提高模型预测能力，也没有把季度回测包装成年度准确性。原有未来年度图、历史检验、修订与来源视图保留。</p><img src="final-current-year.png" alt="当年季度与全年摘要实际页面">
<h2>原有结果与数据保护</h2><ul><li>原4,825条研究记录结束核查时逐条完全一致，无测试财务数据混入日常库。</li><li>本轮只修改展示相关文件与新增只读比较路由/纯比较模块；财务来源、计算公式、默认参数、汇率处理、引用与语义核验规则未改。对照本轮开始的哈希清单，288个原文件不变。</li><li>旧b46c1b4a2a完整HTML、Word、PDF均通过实际按钮下载。HTML与修复前逐字节相同；Word及PDF解析正文与旧文件完全相同。未用文件容器时间戳相同来代替内容核验。</li><li>测试使用临时隔离数据库。布局服务仅提供隔离文字页面和生产静态文件，拒绝POST，验证结束已关闭；日常8012服务保留。</li></ul><p>{link('final-checks.json','源码和记录保护检查')} · {link('source-before.json','开始时源码哈希')} · {link('export-checks.json','导出一致性证据')} · {link('api-checks.json','空版本/不存在版本/健康检查')} · {link('normal-console.json','日常页面控制台')}</p>
<h2>测试汇总</h2><table><tr><th>类别</th><th>结果</th><th>证据</th></tr><tr><td>后端</td><td>832项通过</td><td>{link('logs/backend-tests-isolated.log','日志')}</td></tr><tr><td>前端</td><td>427项通过</td><td>{link('logs/frontend-tests.log','日志')}</td></tr><tr><td>估值升级模块</td><td>28项通过</td><td>{link('logs/upgrade-tests.log','日志')}</td></tr><tr><td>浏览器</td><td>20项通过；失败0项</td><td>{link('browser-results.json','矩阵数据')}</td></tr></table>
<h2>实际操作矩阵</h2><div class="table"><table><tr><th>编号</th><th>项目</th><th>环境</th><th>状态</th><th>结果</th><th>证据</th></tr>{rows}</table></div>
<h2>剩余问题与未验证范围</h2><div class="warn"><ul><li>泡泡玛特WO仍缺可靠业务传导依据；较新候选WT仍未通过。此批显示差异，没有放宽审核或编造观点来补满。</li><li>本机宏观主预测尚未建立独立年度验证；本批只改善已有结果的可读性与状态，不承诺预测正确。</li><li>三UE详细成本、驱动树、动态现金路径和更细市场测算属于后续批次，本批没有提前改动其公式。</li><li>没有新发起付费AI专家整条生成链；专家布局验证采用生产样式与渲染器的隔离边界样例，与真实公司报告的日常浏览分别记录。</li><li>没有单独实操真实浏览器200%缩放；已完成1440桌面和390窄屏验证，二者不能冒称真实缩放测试。</li><li>没有在原生Word中逐页排版审阅或重新人工核对全部外部原文；导出正文一致性不能替代这些核验。</li><li>腾讯历史每股DCF等既有数据缺口未硬算，本轮保存报告仍按原状态展示；这批通过不代表所有模型、公司及研究结论全部正常。</li></ul></div>
</main></html>'''
p=OUT/'report.html';p.write_text(body)
soup=BeautifulSoup(body,'html.parser');missing=[a['href'] for a in soup.select('a[href]') if not a['href'].startswith('http') and not (OUT/a['href']).exists()];missing += [i['src'] for i in soup.select('img') if not (OUT/i['src']).exists()];assert not missing,missing
(OUT/'summary.json').write_text(json.dumps({**r,'exports_unchanged':True,'remaining':['泡泡玛特WO及较新候选WT证据缺口','宏观主预测独立验证','后续三UE驱动、详细成本与动态现金路径'],'report':'report.html'},ensure_ascii=False,indent=2))
print('Report and 20-case evidence matrix saved; local links validated.')
