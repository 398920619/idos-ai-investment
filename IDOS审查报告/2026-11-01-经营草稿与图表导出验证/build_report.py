"""Assemble evidence already collected; no API calls or financial computation."""
from collections import Counter
from html import escape
from pathlib import Path
import json
import re
import shutil
from pypdf import PdfReader

OUT = Path(__file__).resolve().parent
def read(name): return json.loads((OUT / name).read_text())
cases = read('browser-results.json')
assert len(cases) == len({item['id'] for item in cases}) == 31
assert all(item['status'] == '通过' for item in cases)
for item in cases:
    assert all((OUT / name).is_file() for name in item['evidence'])
logs = OUT / 'logs'
backend = int(re.search(r'Ran (\d+) tests', (logs / 'backend-tests-isolated.log').read_text()).group(1))
frontend = int(re.search(r'ℹ tests (\d+)', (logs / 'frontend-tests.log').read_text()).group(1))
upgrade = int(re.search(r'Ran (\d+) tests', (logs / 'upgrade-tests.log').read_text()).group(1))
assert (backend, frontend, upgrade) == (860, 449, 28)
compatibility = read('compatibility-check.json')
exports = read('export-checks.json')
assert len(exports) == 6 and all(item['charts'] == 4 for item in exports)
rendered = []
for scope in ('main', 'full'):
    for kind, path in [('PDF', OUT / 'exports' / (scope + '.pdf')),
                       ('Word', OUT / 'exports' / ('word-' + scope + '-final') / (scope + '.pdf'))]:
        pdf = PdfReader(path)
        text = ''.join(page.extract_text() for page in pdf.pages)
        assert all(term in text for term in ('现金', '经营', '隔离', '累计项目现金'))
        rendered.append({'format': kind, 'scope': scope, 'pages': len(pdf.pages), 'all_pages_visually_reviewed': True})
assert sum(item['pages'] for item in rendered) == 52
before = OUT / 'exports/before-font-fix'
for name in ('word-main-render', 'word-full-render', 'word-main-all-pages.png', 'word-full-all-pages.png'):
    path = OUT / 'exports' / name
    if path.exists():
        before.mkdir(exist_ok=True)
        shutil.move(str(path), str(before / name))
if before.exists():
    (before / '说明.txt').write_text('修复前的缺字诊断，仅用于记录问题。最终 Word 验证请查看 word-main-final 与 word-full-final。')
summary = {'date': '2026-11-01', 'scope': '经营草稿恢复、组合报告图表和中文字体兼容',
           'automated_tests': {'backend': backend, 'frontend': frontend, 'upgrade': upgrade, 'total': backend + frontend + upgrade},
           'browser_checks': dict(Counter(item['status'] for item in cases)), 'browser_total': len(cases),
           'combined_exports': len(exports), 'legacy_word_download': True, 'rendered': rendered,
           'compatibility': compatibility, 'ai_requests': 0,
           'remaining': ['缺少可靠的同店同期间经营量、现金成本及税费/资本投入与收付时序，不能由集团费用或年末店数硬推单位UE。',
                         '草稿仅在当前标签页暂存，不承诺关闭标签页、跨设备或跨浏览器同步；本地存储故障仅做隔离自动化验证。',
                         '静态导出图表不含网页交互；Word已用内置LibreOffice逐页渲染，没有在Microsoft Word GUI逐台验证。',
                         '已有腾讯历史每股DCF等口径缺口未在本批改算；未重新生成SWOT/TOWS或降低证据标准。']}
(OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
def link(path, label): return '<a href="' + escape(path, quote=True) + '">' + escape(label) + '</a>'
matrix = ''
for case in cases:
    number = int(case['id'][1:])
    environment = '日常服务 · 保存快照' if 24 <= number <= 29 or number == 31 else '8042 · 隔离假设/故障测试'
    matrix += '<tr><td>' + case['id'] + '</td><td>' + escape(case['name']) + '<small>' + environment + '</small></td><td><span class="pass">通过</span></td><td>' + escape(case['actual']) + '</td><td>' + ' · '.join(link(name, '截图' if name.endswith('.png') else 'DOM') for name in case['evidence']) + '</td></tr>'
downloads = ''.join('<tr><td>' + ('主报告' if e['scope'] == 'main' else '完整报告') + '</td><td>' + e['format'].upper() + '</td><td>4 图；公司、基础报告与经营版本匹配；数值未重算</td><td>' + link('exports/' + e['scope'] + '.' + e['format'], '验证文件') + '</td></tr>' for e in exports)
remaining = ''.join('<li>' + escape(item) + '</li>' for item in summary['remaining'])
source = read('primary-source-check.json')
html = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>IDOS · 经营草稿与图表导出验证</title>
<style>body{margin:0;background:#f5f7fb;color:#14233e;font:15px/1.8 system-ui,-apple-system,"PingFang SC",sans-serif}main{max-width:1260px;margin:32px auto;padding:0 24px}header,section{background:white;border:1px solid #e2e8f3;border-radius:18px;padding:24px;margin-bottom:22px;box-shadow:0 6px 22px #162c5405}h1{font-size:29px;margin:6px 0}h2{font-size:21px}h3{font-size:17px}a{color:#3f59b8;text-decoration:none}a:hover{text-decoration:underline}small,.muted{display:block;color:#6d7d96}strong{color:#253c6c}.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}.cards article{background:#f1f5fd;padding:15px;border-radius:12px}.cards b{display:block;font-size:28px;color:#3858b4}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}th,td{border-bottom:1px solid #e5eaf2;padding:12px;text-align:left;vertical-align:top}th{background:#f1f5fb;white-space:nowrap}.pass{color:#187443;white-space:nowrap}img{max-width:100%;height:auto;border:1px solid #e2e8f3;border-radius:10px}.notice{background:#fff8e7;padding:14px 18px;border-radius:10px}li{margin:9px 0}code{word-break:break-all}@media(max-width:650px){main{padding:0 12px}.cards{grid-template-columns:1fr 1fr}section,header{padding:16px}}</style>
<main><header><small>2026-11-01 · 本批修复与验证 · AI 请求 0 次</small><h1>经营草稿、图表导出与中文兼容</h1><p>本批功能问题已修复；真实单位经营数据不足的地方继续保留缺口。计算引擎与日常已有研究版本未改写。</p><div class="cards"><article><b>1,337</b>自动化测试通过</article><article><b>31 / 31</b>本批浏览器实操通过</article><article><b>6 + 1</b>组合导出＋旧版 Word 下载</article><article><b>52</b>PDF / Word 渲染页复核</article></div></header>
<section><h2>修复结果</h2><ol><li><strong>草稿刷新恢复：</strong>商业画布、三个 UE、成本动态行、驱动模板、逐月现金与原文来源一起暂存。以公司、基础报告、财报期间和财报币种隔离；零值保留，缺项不变零。</li><li><strong>冻结版本与异步状态：</strong>明确打开历史版本时不自动替换为草稿；恢复草稿后清空旧结果与导出状态。保存失败保留输入；目录返回较晚时不覆盖期间新编辑，也不重选旧版本。</li><li><strong>组合导出补齐图表：</strong>主报告和完整报告的 HTML、Word、PDF 都带三个已核对成本瀑布图和逐月现金图。只读取所选冻结结果；不重算，不补缺月，不隐藏亏损，不把融资当项目回本。</li><li><strong>中文字体：</strong>PDF 内嵌中文字体；Word 嵌入可编辑文字所需的字体子集，修复在无系统中文字体环境下的正文缺字。逐页复核以 word-*-final 为准，修复前诊断已另存。</li></ol></section>
<section><h2>真实数据：补充线索，未硬算 UE</h2><p>核对了泡泡玛特 2025 年官方年报的五项线索：中国业务零售期末店数、零售收入、计入销货成本的存货成本、员工及运输物流费用。保留财报原币 CNY、千元单位、印刷页与 PDF 页定位。核对日不是披露日，发布日期未单独核实。</p><p>''' + link(source['url'], '官方年报原文') + ' · 印刷页 21 / PDF 第 22 页，印刷页 284 / PDF 第 285 页。<br>' + link('primary-page-21.png', '经营表原页') + ' · ' + link('primary-page-284.png', '费用表原页') + '''</p><div class="notice">集团费用不等于单店现金费用，期末店数不等于加权营业月数；按性质和按功能披露的费用不能重复相加。这五项只在编辑区作为披露线索，未回填历史报告或 UE 输入，未把未经核验的假设提升为事实。</div><p>来源 SHA-256：<code>''' + source['sha256'] + '''</code></p></section>
<section><h2>验证范围和边界</h2><p>自动化：后端 860、前端 449、升级模块 28，均通过。浏览器 31 项中，24 项使用隔离服务 8042，7 项使用日常服务 8012。真实公司读取已有快照，不更新行情或调用 AI；UE_TEST 的数值明确为假设测试，未进入日常记录。</p><p>保存失败由隔离服务返回一次 503，浏览器真实点击保存、刷新并核对草稿。存储不可用、配额故障与异步乱序由独立自动化模拟，未冒充浏览器实操。390 像素页面实测无水平溢出，键盘 Enter 清除草稿通过。</p><p>主/完整 PDF 共 23 页；Word 用内置 LibreOffice 转成 29 页，已逐页查看中文字、项目符号、表格及图表。Word 和 PDF 的图像像素与 HTML 相同，版本、原始输入和现金数值一致。没有把文件解析冒充 Microsoft Word GUI 实测。</p><p>起始 312 份源码中，303 份未改变；business_research.py 和 business_detail.py 与本轮起始文件逐字节一致。日常 4,825 条记录无新增或删除，研究记录及已有经营版本内容未改写；服务正常重启刷新了原有 58 条诊断建议。隔离库原三个经营版本保持不变，仅明确保存一个新测试版本。</p><p>''' + ' · '.join(link('logs/' + name, label) for name, label in [('backend-tests-isolated.log','后端日志'),('frontend-tests.log','前端日志'),('upgrade-tests.log','升级模块日志')]) + ' · ' + link('compatibility-check.json','兼容性与数据保护') + ' · ' + link('service-check.json','日常服务健康检查') + '''</p></section>
<section><h2>实际浏览器覆盖矩阵</h2><p class="muted">这是本批差异回归，共 31 项；不是全站所有功能的重新验收。31 通过，0 失败，0 阻塞，0 未测试（仅限下表列出的本批项目）。</p><div class="scroll"><table><thead><tr><th>编号</th><th>测试项 / 环境</th><th>结论</th><th>操作结果</th><th>证据</th></tr></thead><tbody>''' + matrix + '''</tbody></table></div></section>
<section><h2>下载与渲染证据</h2><div class="scroll"><table><tr><th>范围</th><th>格式</th><th>检查</th><th>文件</th></tr>''' + downloads + '''<tr><td>旧阿里版本</td><td>WORD</td><td>冻结报告及经营版本对应；原无经营明细，未造图；保留可编辑文字及中文字体</td><td>''' + link('exports/legacy-09988.docx','验证文件') + '''</td></tr></table></div><p class="muted">以上为验证副本；UE_TEST 文件只用于功能检查，不是真实公司报告。</p><p>''' + link('export-checks.json','六种导出核对') + ' · ' + link('legacy-export-check.json','旧版核对') + ' · ' + link('exports/word-main-final-part1.png','主报告 Word 渲染') + ' · ' + link('exports/word-full-final-part4.png','完整报告 Word 图表页') + '''</p></section>
<section><h2>仍有的缺口</h2><ul>''' + remaining + '''</ul><p>已停止本轮隔离服务并关闭隔离标签页；日常服务 8012 保持运行。新增 Pillow / fonttools 依赖已在本机项目解释器安装；其他环境需按更新后的 requirements.txt 安装依赖，字体随代码提供，运行时不下载字体。</p></section>
<section><h2>页面证据</h2><h3>刷新恢复（隔离假设）</h3><img src="B04.png" alt="隔离服务恢复草稿的实际页面"><h3>官方披露线索（日常服务）</h3><img src="B24.png" alt="日常泡泡玛特来源线索界面"></section></main></html>'''
(OUT / 'report.html').write_text(html)
print('Report generated: 1337 tests; 31 browser checks; 7 downloaded files; 52 rendered pages.')
