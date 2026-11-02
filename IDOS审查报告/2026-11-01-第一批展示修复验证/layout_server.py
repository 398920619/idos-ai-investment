"""Isolated text-only boundary fixture; shares production renderers, no data APIs."""
import http.server,subprocess,json
from pathlib import Path
from urllib.parse import urlparse
ROOT=Path(__file__).resolve().parents[2];STATIC=ROOT/'idos_app/static'
BASELINE=subprocess.check_output(['git','show','HEAD:idos_app/static/research.css'],cwd=ROOT)
HTML='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>IDOS · 隔离布局边界验证</title><link rel="stylesheet" href="/static/styles.css"><link rel="stylesheet" href="RESEARCH"><body><main style="max-width:1320px;margin:24px auto;padding:20px"><h1>隔离布局验证 · 非公司财务或投资分析</h1><p>仅使用明确标注的占位文字验证宽表格、长来源、长论证。无AI、无计算、无保存接口。</p><button id="legacy" onclick="mode(false)">旧版长文本与宽表格</button><button id="paired" onclick="mode(true)">结构化逐条论证</button><div id="expPaired" class="research-debate"></div><div class="research-pipeline-layout"><div class="val-left"><div class="card"><h3>支持论点与成立条件</h3><div id="expBull"></div></div><div class="card"><h3>下一步验证任务</h3><p>布局验证结束标记：支持区域所有内容必须可读。</p></div></div><div class="val-right"><div class="card"><h3>针对论点的反方质询</h3><div id="expBear"></div></div><div class="card"><h3>分歧与资料缺口</h3><p>布局验证结束标记：反方所有内容必须可读。</p></div></div></div></main><script src="/static/vendor/marked/marked.umd.js"></script><script src="/static/expert-view.js"></script><script>
const claim={claim_id:'layout-only-1',claim:'隔离占位论点：'+('用于检查长内容的连续文字。'.repeat(30)),claim_type:'scenario',mechanism:'布局占位推理。'.repeat(50),supporting_quote:'隔离文本，不是公司资料。'.repeat(80),source:'https://example.invalid/'+('long-path-'.repeat(80)),counterargument:'布局占位反证。'.repeat(30)};
const challenge={...claim,claim_id:'layout-only-2',claim:'隔离质询：不据此判断公司经营',targets_claim_ids:['layout-only-1']};
const md='|'+Array.from({length:36},(_,i)=>'布局列'+i).join('|')+'|\\n|'+Array(36).fill('---').join('|')+'|\\n|'+Array(36).fill('文本占位').join('|')+'|';
function mode(paired){document.getElementById('expBull').innerHTML='<div class="markdown">'+marked.parse(md)+'</div>'+renderExpertChainHtml([claim],true);document.getElementById('expBear').innerHTML='<p>反方正文起点：必须独立可读，不被左侧表格遮挡。</p>'+renderExpertChainHtml([challenge],true);renderPairedExpertDebate(paired?{research_bull:{evidence_chain:[claim]},research_bear:{evidence_chain:[challenge]}}:{});}mode(false);
</script></html>'''
class Handler(http.server.BaseHTTPRequestHandler):
 def do_GET(self):
  path=urlparse(self.path).path
  if path=='/layout':data=HTML.replace('RESEARCH','/baseline.css' if 'baseline=1' in self.path else '/static/research.css').encode();kind='text/html; charset=utf-8'
  elif path=='/baseline.css':data=BASELINE;kind='text/css'
  elif path.startswith('/static/'):
   target=(STATIC/path[len('/static/'):]).resolve()
   if not target.is_relative_to(STATIC) or not target.is_file():self.send_error(404);return
   data=target.read_bytes();kind='text/css' if target.suffix=='.css' else 'application/javascript'
  else:self.send_error(404);return
  self.send_response(200);self.send_header('Content-Type',kind);self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
 def do_POST(self):self.send_error(405,'Read-only fixture')
 def log_message(self,*args):pass
http.server.ThreadingHTTPServer(('127.0.0.1',8041),Handler).serve_forever()
