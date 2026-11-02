"""Build an audit from actual source, test, browser and immutable-run evidence."""
import hashlib
import html
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
TMP = Path('/tmp/idos-public-research-20261030')
sys.path[:0] = [str(ROOT/'idos_app/backend'), str(ROOT/'idos_app')]
from public_research import POPMART_REPORTS, ACCESS_REQUIREMENTS
from pypdf import PdfReader

def load(name):
    return json.loads((OUT/name).read_text())

e = html.escape
source_rows = []
for source in POPMART_REPORTS:
    pdf = ROOT/'idos_app/upgrade/cache/public-disclosures'/f"{source['expected_sha256']}.pdf"
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == source['expected_sha256']
    pages = len(PdfReader(pdf).pages)
    source_rows.append({**source, 'pages': pages, 'full_file_verified': True,
                        'verified_at': '2026-10-30', 'cache_sha256': source['expected_sha256']})
assert sum(s['pages'] for s in source_rows) == 85
(OUT/'public-source-manifest.json').write_text(json.dumps(source_rows, ensure_ascii=False, indent=2))

browser = load('browser-results.json')
assert len(browser) == 14 and all(b['status'] == '通过' for b in browser)
report = json.loads((TMP/'company-report.json').read_text())
audit = load('normal-import-audit.json')
changes = load('source-change-audit.json')
exports = load('export-validation.json')
assert len(exports) == 3 and all(r['status'] == '通过' for r in exports)
tests = {}
for label, filename, expected in [('后端','backend-tests.log',816), ('前端','frontend-tests.log',413), ('估值相关','upgrade-tests.log',28)]:
    log = (OUT/'logs'/filename).read_text()
    if label == '前端':
        assert re.search(r'pass 413\b',log) and re.search(r'fail 0\b',log)
    else:
        assert f'Ran {expected} tests' in log and log.rstrip().endswith('OK')
    tests[label] = {'count': expected, 'status': '通过', 'log': 'logs/'+filename}
assert sum(t['count'] for t in tests.values()) == 1257

remaining = [
    {'id':'R15', 'name':'W类观点完整性', 'status':'失败',
     'actual':'保存版本的W未通过原文引用校验。发现并修复服务端卡片最长1100字、校验仅接受800字的长度冲突；新卡片限700字且24张真实原文卡离线核对通过。本轮未追加AI生成，不能声称新W输出已通过。',
     'evidence':['B06-dom.txt','report-diagnostics.json','real-source-card-validation.json']},
    {'id':'R16', 'name':'四类TOWS完整性', 'status':'失败',
     'actual':'SO把宏观消费推为潮玩需求，ST将标签合规用来处理关税成本，均被语义复核拒绝；WO/WT缺少已通过核验的W前提。保留缺口，没有降级验收或拼接模板。',
     'evidence':['B06-dom.txt','B09-dom.txt','report-diagnostics.json']},
]
matrix = browser + remaining
summary = {'date':'2026-10-30','company':'09992 泡泡玛特','version':report['version'],
    'public_full_pdfs':4,'pages':85,'automated_tests':tests,'automated_passed':1257,
    'browser_functional_checks':14,'browser_functional_passed':14,
    'report_completeness_checks':2,'report_completeness_failed':2,
    'matrix_total':len(matrix),'matrix_passed':14,'matrix_failed':2,'matrix_blocked':0,'matrix_not_tested':0,
    'ai_requests':8,'ai_request_limit':8,'additional_ai_after_fix':0,
    'report_quality':report['quality_gate'],'strategy_counts':{k:v['count'] for k,v in report['strategy_coverage'].items()},
    'old_records_preserved':audit['old_records_unchanged'],
    'normal_service':'http://127.0.0.1:8012/analysis?tab=report',
    'limitations':['4份为经核验固定全文目录；尚未实现全市场或最新研报自动发现。',
       '文本逐页提取与机构原文可追溯，不代表85页每项观点已独立核验。',
       '原有模型的计算逻辑和默认参数未变；本轮没有独立审计所有模型金融假设。',
       'Word完成实际下载和内容解析，未在Word应用中逐页审阅；PDF解析34页、macOS渲染抽查首页，未逐页人工审阅。',
       '本机Poppler缺中文映射，PDF外观改用macOS原生渲染验证；没有修改产品导出或系统字体。',
       '引文长度与来源分配修复经自动化及真实材料离线验证，未追加付费整流程重跑。']}
(OUT/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
(OUT/'coverage-matrix.json').write_text(json.dumps(matrix, ensure_ascii=False, indent=2))

def links(items):
    return ' · '.join(f'<a href="{e(p,quote=True)}">{e(p)}</a>' for p in items)

sources_html = ''.join(f'''<tr><td>{e(s['provider'])}<small>{e(s['research_scope'])}</small></td>
    <td>{e(s['published_at'])}<small>{e(s.get('publication_note','采用PDF封面日期'))}</small></td>
    <td>{s['pages']}页</td><td>完整文件与文字提取已核对<small>观点与预测仍待独立核验</small></td>
    <td><a href="{e(s['url'],quote=True)}#page=1">原始PDF</a><small>{e(s['cache_sha256'][:20])}…</small></td></tr>''' for s in source_rows)
matrix_html = ''.join(f'''<tr><td>{e(row['id'])}</td><td>{e(row['name'])}<small>{e(row.get('mode','实际报告完整性检查'))}</small></td>
    <td><span class="{'bad' if row['status']=='失败' else 'ok'}">{e(row['status'])}</span></td><td>{e(row['actual'])}</td><td>{links(row['evidence'])}</td></tr>''' for row in matrix)
paid_html = ''.join(f'<li><a href="{e(p["source"],quote=True)}">{e(p["provider"])}</a>：{e(p["status"])}。{e(p["note"])}</li>' for p in ACCESS_REQUIREMENTS)
test_html = ''.join(f'<li>{e(name)}：{row["count"]} 项通过，<a href="{row["log"]}">最终日志</a></li>' for name,row in tests.items())
limits_html = ''.join(f'<li>{e(note)}</li>' for note in summary['limitations'])
document = f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>公开研报接入与有上限验证 · 2026-10-30</title><style>
body{{margin:0;background:#f5f7fc;color:#19233b;font:15px/1.8 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}}
main{{max-width:1180px;margin:36px auto;padding:0 22px}}header,section{{background:white;border:1px solid #e1e7f2;border-radius:18px;padding:25px;margin:18px 0}}h1{{font-size:28px;line-height:1.4}}h2{{font-size:20px}}small{{display:block;color:#66748c;line-height:1.5;margin-top:5px}}a{{color:#325bd0;overflow-wrap:anywhere}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{text-align:left;padding:12px;border-bottom:1px solid #e3e8f1;vertical-align:top}}th{{background:#f1f4fa}}.scroll{{overflow:auto}}.ok{{color:#16844c}}.bad{{color:#b34a19}}.notice{{background:#fff5e9;border-left:4px solid #de9d42;padding:16px}}.metrics{{display:flex;gap:12px;flex-wrap:wrap}}.metrics div{{background:#f0f4fc;padding:14px 20px;border-radius:12px}}b{{font-size:23px}}img{{max-width:100%;border:1px solid #dfe5f0;border-radius:12px}}code{{overflow-wrap:anywhere}}li{{margin:7px 0}}
</style><main><header><small>IDOS · 2026-10-30 · 真实公开材料 / 单次AI请求限额8</small>
<h1>泡泡玛特公开研报接入与验证</h1><p>已接入四份完整公开PDF，保留机构、原始日期、原文引用和页码。新生成结果已作为候选版本保存到日常服务；财务输入、计算逻辑及默认参数未变。</p>
<div class="metrics"><div><b>4 / 85</b><small>完整PDF / 总页数</small></div><div><b>1,257</b><small>自动测试通过</small></div><div><b>14 + 2</b><small>功能检查通过 / 研究完整性未达标</small></div><div><b>8 / 8</b><small>实际模型请求 / 授权限额</small></div></div>
<p class="notice">本轮没有把缺失内容硬补齐。核心章节达到最低审阅条件，S3条、O1条、T3条；W与四类TOWS仍有缺口。页面与导出都保持“候选 / 仍有缺口”。引文长度冲突已修复，但修复后没有追加付费整流程生成。</p>
<p>日常入口：<a href="http://127.0.0.1:8012/analysis?tab=report">报告中心</a> → 泡泡玛特 → 最新尝试。版本 <code>{e(report['version'])}</code>。</p></header>
<section><h2>实际接入的全文</h2><p>按文件SHA256绑定标题、日期与机构；四份均完整下载并逐页提取文字。辉立网页与封面日期差异保留；DBS为行业研究，民生为历史研究。材料不回填财务字段。</p><div class="scroll"><table><thead><tr><th>机构 / 范围</th><th>日期</th><th>页数</th><th>获取与核验状态</th><th>原文 / 文件标识</th></tr></thead><tbody>{sources_html}</tbody></table></div>
<p>{links(['public-source-manifest.json','B04-original-pdf.png','real-source-card-validation.json'])}</p>
<h2>待登录、付费或授权，未接入</h2><ul>{paid_html}</ul><p>未购买研报或订阅，未使用新的第三方账号，不把摘要、索引和搜索结果标成全文。公开可读仅用于本机研究和短引溯源；原PDF留在已有忽略缓存和独立临时目录，证据包不另附全文副本。</p></section>
<section><h2>本轮修复与兼容性</h2><ul><li>公共全文采集复用原有安全PDF读取器，最多两个并发；单份失败仅保留元数据与具体原因，不抹掉其他来源。</li>
<li>区分完整PDF、文字提取覆盖与观点核验；显示机构、范围、原日期及原页链接。</li><li>修复最长1100字的服务端卡片撞上800字引用校验上限，改为最多700字连续原文；没有放宽引用和语义规则。</li>
<li>调整来源分配顺序，防止单一来源占满检索槽位。24张真实原文卡离线核对全通过。</li><li>保留准确的现有候选、快照、研究过程和直接引用的原始接口记录。新增7条本地记录，原有{audit['old_records_unchanged']:,}条逐项哈希未变，没有提升为已核验报告。</li>
<li>任务开始时284个源文件中274个完全未变；改动仅研究采集、检索与展示相关10个已有文件，另新增采集模块及测试。既有P2修改保持原样。</li></ul><p>{links(['source-change-audit.json','normal-import-audit.json','B05-comparison.json'])}</p></section>
<section><h2>测试与真实操作结果</h2><ul>{test_html}</ul><p>实际操作获取数据、生成一次受限报告、展开证据、打开原始英文PDF、下载核验JSON、核对财务字段及模型、阅读保存版本、刷新、导出三种格式，并在8012检查泡泡玛特、腾讯及A股银行旧版报告。两次加载的快照标识、缓存说明和核查时间不同，模型输出和全部财务字段相同，未将它们称为同一个快照。</p>
<p>三种导出已核对公司、版本、四家机构、原始日期及页码锚点；PDF34页，macOS原生首页渲染抽查通过。{links(['export-validation.json','export-preview.png'])}</p>
<p>16个定向验收项：14通过、2失败、0阻塞、0未测试。失败项是研究内容完整性，未被计入功能通过。不是全站每个按钮的重新验收。</p>
<div class="scroll"><table><thead><tr><th>编号</th><th>检查项</th><th>结果</th><th>实际结果</th><th>证据</th></tr></thead><tbody>{matrix_html}</tbody></table></div></section>
<section><h2>剩余问题与建议顺序</h2><ol><li>先用已经修复的检索与引用路径，在另一次明确有上限的验证中核验W输出；本轮8次限额已用完，没有自动重跑。</li><li>W通过后再研究WO/WT；SO/ST需更贴合公司和品类的外部前提及可解释的成本、执行机制，不能把宏观消费、合规要求拼成自动策略。</li><li>固定目录尚未自动发现最新研报，2024/2025材料不能当作2026最新经营事实。董事与治理、单位经济、品类需求及渠道效果仍有研究缺口，详见候选报告。</li></ol>
<h2>验证范围及环境限制</h2><ul>{limits_html}</ul><p>数据方式：本轮公司数据为真实接口快照；公开研报为原机构/公开PDF完整文件；自动测试使用隔离fixture与故障模拟。真实AI验证通过8035隔离数据库执行一次，8个阶段共8个请求；没有生成测试财务数据进入日常库。之后精确保留真实候选及依赖，没有重算或重写原版本。8035测试服务已关闭，8012已更新且正常响应。</p>
<p>初次测试启动器曾提前读取请求体，导致本地测试请求等待，修正前未发生AI调用；一次重定向空白也属测试启动器问题，不计作产品缺陷。{links(['qa-launcher-correction.json'])}</p></section>
<section><h2>日常服务实际截图</h2><img src="normal-report-preview.png" alt="泡泡玛特保存报告、真实币种与策略缺口"><p>本轮未提交或推送Git，也没有改动真实支付、外部发布和授权设置。</p><p>{links(['summary.json','coverage-matrix.json','browser-results.json','report-diagnostics.json'])}</p></section></main></html>'''
(OUT/'report.html').write_text(document)

# Do not accidentally include full broker PDFs/text in a future repository commit.
relocated = []
for path in list((OUT/'sources').glob('*')) + list(OUT.glob('before-*')) + [OUT/'collector-result.json']:
    if path.is_file() and (path.suffix in ('.pdf','.txt','.html') or path.name.startswith('before-') or path.name=='collector-result.json'):
        relative = path.relative_to(OUT)
        dest = TMP/'original-audit-materials'/relative
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.move(path,dest)
        relocated.append({'original':str(relative),'retained_local_path':str(dest)})
(OUT/'raw-artifacts-location.json').write_text(json.dumps(relocated,ensure_ascii=False,indent=2))

from bs4 import BeautifulSoup
soup = BeautifulSoup(document,'html.parser')
for tag in soup.select('[href],[src]'):
    target = tag.get('href',tag.get('src',''))
    if target and not target.startswith(('http:','https:','#')):
        assert (OUT/target).exists(),target
opener = build_opener(ProxyHandler({}))
with opener.open('http://127.0.0.1:8012/api/health',timeout=5) as response:
    assert json.load(response)['status'] == 'ok'
print(json.dumps({'report':str(OUT/'report.html'),'automatic_tests':1257,'functional_browser':14,
                  'research_incomplete':2,'raw_files_retained_outside_repo':len(relocated),'normal_service':'ok'},ensure_ascii=False))
