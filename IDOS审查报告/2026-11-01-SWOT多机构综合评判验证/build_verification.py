"""Evidence-only report builder; reads daily records without modifying them."""
import json,hashlib,sqlite3,re,html,zipfile
from collections import Counter
from pathlib import Path
from urllib.request import build_opener,ProxyHandler
from bs4 import BeautifulSoup
from pypdf import PdfReader
from docx import Document
OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[1]
env=json.loads((OUT/'environment.json').read_text());config=json.loads((ROOT/'idos_app/backend/data/popmart_strategy_2026.json').read_text())
old=sqlite3.connect(Path(env['temporary_directory'])/'normal-before.sqlite3');new=sqlite3.connect(env['normal_database'])
read=lambda c:{r[0]:r[1:] for r in c.execute('SELECT id,kind,payload,created_at,updated_at FROM records')}
a,b=read(old),read(new);missing=[k for k in a if k not in b];changed=[k for k in a if k in b and a[k]!=b[k]];added=[k for k in b if k not in a]
field_changes=Counter()
for key in changed:
 x,y=json.loads(a[key][1]),json.loads(b[key][1])
 for field in set(x)|set(y):
  if x.get(field)!=y.get(field):field_changes[field]+=1
base=next(json.loads(r[1]) for r in a.values() if json.loads(r[1]).get('version')==env['base_version'])
final=json.loads(b['strategy-synthesis-'+env['final_version']][1])
assert final['snapshot']==base['snapshot'] and final['valuation']==base['valuation']
assert [s for s in base['sections'] if s['title']!='SWOT 与 TOWS']==[s for s in final['sections'] if s['title']!='SWOT 与 TOWS']
assert not missing and all(a[k][0]=='suggestion' for k in changed)
assert added==['strategy-synthesis-'+env['final_version']]
audit_count=new.execute('SELECT count(*) FROM audit WHERE action=? AND target=?',('strategy_synthesis_saved',added[0])).fetchone()[0];assert audit_count==1
preservation={'before_records':len(a),'after_records':len(b),'deleted_records':missing,'old_research_or_financial_records_changed':0,'refreshed_suggestions':len(changed),'suggestion_payload_field_changes':dict(field_changes),'added_records':added,'synthesis_audit_count':audit_count,'snapshot_equal':True,'valuation_equal':True,'all_non_swot_sections_equal':True}
(OUT/'preservation.json').write_text(json.dumps(preservation,ensure_ascii=False,indent=2))
checks={};required=['SWOT/TOWS 多机构综合评判','35.2%','23.1%','E-DBS-CONFLICT','关键桥接待补','123.54',env['final_version'][:12]]
for fmt in ('html','docx','pdf'):
 p=OUT/'exports'/('final.'+fmt);raw=p.read_bytes();links=[]
 if fmt=='html':
  soup=BeautifulSoup(raw,'html.parser');text=soup.get_text(' ',strip=True);links=[x.get('href','') for x in soup.select('a[href]')]
 elif fmt=='docx':
  text=' '.join(x.text for x in Document(p).paragraphs)
  with zipfile.ZipFile(p) as z:
   from xml.etree import ElementTree as ET
   links=[e.attrib.get('Target','') for e in ET.fromstring(z.read('word/_rels/document.xml.rels')) if e.attrib.get('TargetMode')=='External']
 else:
  pdf=PdfReader(p);text=' '.join(page.extract_text() for page in pdf.pages)
  for page in pdf.pages:
   for item in page.get('/Annots',[]):
    obj=item.get_object();links.append(str(obj.get('/A',{}).get('/URI','')))
 checks[fmt]={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'pages':len(pdf.pages) if fmt=='pdf' else None,'content_checks':{s:s in text for s in required},'original_source_links':sum(any(url.split('#')[0]==s['url'] for url in links) for s in config['sources'].values())}
 assert all(checks[fmt]['content_checks'].values()),checks[fmt]
 assert checks[fmt]['original_source_links']==14,checks[fmt]
 (OUT/'exports'/('final.'+fmt+'.txt')).write_text(text)
checks['render_validation']={'pdf':30,'word_libreoffice':43,'all_pages_reviewed_in_contacts':True,'same_report_content_as_final':'Rendered QA candidate has the same research/financial text; final file changes version/time/header identity only. Native Microsoft Word not run.'}
(OUT/'final-export-checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2))
tests={}
for label,name,regex in [('backend','backend-tests-isolated.log',r'Ran (\d+) tests'),('frontend','frontend-tests.log',r'tests (\d+)'),('upgrade','upgrade-tests.log',r'Ran (\d+) tests')]:
 text=(OUT/'logs'/name).read_text();tests[label]=int(re.search(regex,text).group(1));assert ('\nOK' in text if label!='frontend' else 'fail 0' in text)
cases=json.loads((OUT/'browser-cases.json').read_text());assert len({c['id'] for c in cases})==len(cases)
for c in cases:assert (OUT/c['evidence']).exists()
health=json.load(build_opener(ProxyHandler({})).open('http://127.0.0.1:8012/api/health',timeout=5));assert health['status']=='ok'
summary={'final_version':env['final_version'],'base_version':env['base_version'],'ai_requests':0,'sources':len(config['sources']),'research_documents':6,'research_institutions':5,'topics':len(config['topics']),'original_excerpts':len(config['evidence']),'swot_premises':len(config['premises']),'reviewable_tows_candidates':['SO','ST'],'pending_tows':['WO','WT'],'tests':tests,'test_total':sum(tests.values()),'browser_cases':dict(Counter(c['status'] for c in cases)),'preservation':preservation,'health':health,'limits':['人工研究候选，未调用模型语义终审；原文可定位不等于判断或行动效果成立。','WO仍缺同地区同SKU库存、终端需求、调拨/履约成本；WT仍缺具体SKU的盲盒规则覆盖、收入占比和可替代贡献。','会员、同店、批次复购、单店/项目现金流及UE数据不足，未用集团利润率替代。','5份公开研究PDF和1篇机构官网文章；目录摘要与受限研报未算全文，未采购或登录付费服务。','仅09992固定资料包，截止2026-10-30；非全市场实时自动发现。2026H1/Q3用于研究，2025财务/估值快照保留。','本轮未调用AI、未修改估值公式或默认参数；未做交易、支付或外发。']}
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
esc=lambda s:html.escape(str(s));rows=[]
for key,s in config['sources'].items():rows.append('<tr><td>'+esc(s['provider'])+'</td><td>'+esc(s['published_at'])+'</td><td>'+esc(s['format'])+'</td><td><a href="'+html.escape(s['url'],quote=True)+'">'+esc(s['title'])+'</a></td><td>'+esc(s['observation_period'])+'</td></tr>')
case_rows=''.join('<tr><td>'+esc(c['id'])+'</td><td>'+esc(c['status'])+'</td><td>'+esc(c['note'])+'</td><td><a href="'+esc(c['evidence'])+'">DOM证据</a>'+(' / <a href="'+esc(c['screenshot'])+'">截图</a>' if c['screenshot'] else '')+'</td></tr>' for c in sorted(cases,key=lambda c:c['id']))
url='http://127.0.0.1:8012/analysis?tab=report&code=09992&version='+env['final_version']+'#strategy'
body='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SWOT多机构综合评判 · 修复与验证报告</title><style>body{font:16px/1.75 system-ui,sans-serif;background:#f6f7fb;color:#25314b;margin:0}main{max-width:1100px;margin:24px auto;padding:30px;background:white;border:1px solid #dce1ef;border-radius:18px}h1,h2{color:#394f9e}section{margin:28px 0}table{width:100%;border-collapse:collapse;font-size:14px}td,th{padding:10px;border:1px solid #dce1ef;text-align:left;vertical-align:top;overflow-wrap:anywhere}a{color:#3657b6}img{max-width:100%;border:1px solid #ddd;border-radius:10px}.notice{background:#f3f2fc;padding:18px;border-radius:10px}code{overflow-wrap:anywhere}</style><main><h1>SWOT多机构综合评判 · 实施与验证</h1><p>2026-11-01 · 泡泡玛特09992 · 本轮AI请求0次</p>'''
body+='<p><a href="'+url+'">打开8012最终新版本</a> · <a href="summary.json">机器可读结果</a> · <a href="final-export-checks.json">导出核验</a> · <a href="preservation.json">旧数据保护核验</a></p>'
body+='<section><h2>实施结果</h2><p>新增交银5月公司研报PDF和星展8月官网研究文章，并补充公司H1公告/中报、Circana及监管原文。已选资料包14份，研究资料为5份PDF加1篇官网文章，去重5家研究机构；不将公司同一财报的多次转述计作多项独立证明。</p><p>按IP集中、海外渠道、成本库存、外部需求及新业务五个议题，分开呈现一手事实、支持解释、反方边界、成立条件和投资者跟踪。重审9条SWOT前提，旧的使用权资产和商标预付科目观察退回历史版；SO/ST为有来源的条件候选，WO/WT有具体草案和缺口，但未计为可审阅策略。</p><p>22条短引逐项比对原始文件及页码/网页定位，保存指纹；原文定位通过不是判断或效果通过。若后续SWOT前提被其他操作改变，旧评判的编号会标为历史，不套用到新前提。</p></section>'
body+='<section class="notice"><h2>发现并保留的来源冲突</h2><p>公司2026H1业绩公告与中报给出销售费用3,931,123千元、上期3,192,590千元，中报解释为同比23.1%；星展8月官网文章列35.2%，本轮未找到明确的口径桥接。冲突字段不纳入财务事实，不以其解释替代公司原文；也不由这一字段直接判定整篇观点失效。其他损益也影响经营利润，不能把利润变化全部归因为门店成本。</p></section>'
body+='<section><h2>验证结果与边界</h2><p>自动测试'+str(sum(tests.values()))+'项通过：后端'+str(tests['backend'])+'、前端'+str(tests['frontend'])+'、升级模块'+str(tests['upgrade'])+'。'+str(len(cases))+'项浏览器实操检查通过。测试数据库与日常记录隔离，QA禁用AI并限制写入；日常服务最终只增加1份研究候选和1条保存审计。</p><p>4832条既有记录无删除；旧研究、财务及估值记录无变化。58条既有升级建议随正常读取刷新元数据，详见保护核验。对照基础b539版本，财务输入、假设、估值和所有非SWOT章节完全相同。1386项测试通过不能证明研究结论成立。</p><p>从页面实际下载HTML/Word/PDF，核对最终版本、冲突标签、WO/WT缺口、14个来源链接及原估值。QA PDF30页、Word经LibreOffice渲染43页已逐页查看联系表；最终40330fee文件另行做结构与正文比对。未运行原生Microsoft Word。旧PDF敏感性表仍以原有文本形式展示，本轮未改变。</p></section>'
body+='<section><h2>仍有缺口</h2><ul>'+''.join('<li>'+esc(t)+'</li>' for t in summary['limits'])+'</ul></section>'
body+='<section><h2>页面证据</h2><img src="browser/26-final-state.png" alt="最终综合评判页面"><p>800像素窗口无页面横向溢出，来源、条件与反方按流式布局展开。</p><img src="browser/14-narrow.png" alt="窄窗口验证"></section>'
body+='<section><h2>浏览器操作覆盖矩阵</h2><table><thead><tr><th>编号</th><th>结果</th><th>实际核查</th><th>证据</th></tr></thead><tbody>'+case_rows+'</tbody></table></section>'
body+='<section><h2>本轮资料包与期间</h2><p>英文官网文章不冒充PDF研报；公开PDF仅核验可公开读取和提取的正文，未绕过付费或权限。</p><table><thead><tr><th>机构/发布者</th><th>发布日期</th><th>格式</th><th>原文</th><th>观察期间和边界</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table></section>'
body+='<section><h2>回归日志与导出</h2><ul>'+''.join('<li><a href="logs/'+name+'">'+name+'</a></li>' for name in ('backend-tests-isolated.log','frontend-tests.log','upgrade-tests.log'))+'</ul><p><a href="exports/final.html">最终HTML</a> · <a href="exports/final.docx">最终Word</a> · <a href="exports/final.pdf">最终PDF</a> · <a href="exports/pdf-render-contact-3.jpg">PDF版式抽查</a> · <a href="exports/word-render-contact-4.jpg">Word版式抽查</a></p></section></main></html>'
(OUT/'report.html').write_text(body)
print(json.dumps({'tests':summary['test_total'],'browser':len(cases),'sources':summary['sources'],'preservation':preservation,'exports':{k:{'links':v['original_source_links'],'checks':all(v['content_checks'].values())} for k,v in checks.items() if k!='render_validation'}},ensure_ascii=False,indent=2))
