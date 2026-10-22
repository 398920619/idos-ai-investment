import sys,json,tempfile,unittest,io
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import local_store,research_quality as q,policy_context as pc
class ReleaseTests(unittest.TestCase):
 def setUp(self):
  f=tempfile.TemporaryDirectory();self.addCleanup(f.cleanup);p=patch.object(local_store,'DB',Path(f.name)/'test.db');p.start();self.addCleanup(p.stop)
 def test_incomplete_candidate_does_not_replace_complete_report(self):
  good={'company':{'code':'09992'},'version':'good','created_at':'2026-01-01','strategy_coverage':{k:{'count':1} for k in q.KEYS}}
  local_store.add_record('report',good)
  local_store.add_record('report_candidate',{'company':{'code':'09992'},'version':'bad','created_at':'2026-02-01'})
  result=q.latest('09992');self.assertEqual(result['version'],'good');self.assertIn('较早',result['display_notice'])
 def test_cards_have_stable_ids_and_page_not_false_fact(self):
  d={'id':'a','url':'https://example.com/a','content_hash':'same','text':'[PDF页 2]原始文件的一段内容'}
  a=q.evidence_cards([d]);b=q.evidence_cards([{**d,'id':'changed'}])
  self.assertEqual(a[0]['id'],b[0]['id']);self.assertEqual(a[0]['pdf_page'],2);self.assertIn('不等于',a[0]['status'])
 def test_policy_extracts_target_not_percentage_fragment(self):
  r=pc.parse_statement('<p>The Committee decided to raise the target range for the federal funds rate by 1/4 percentage point to 3-3/4 to 4 percent.</p>','https://www.federalreserve.gov/newsevents/pressreleases/monetary20260916a.htm')
  self.assertEqual(r['action'],'加息');self.assertIn('to 4 percent',r['statement']);self.assertEqual(r['published_at'],'2026-09-16')
 def test_same_source_strategy_repeats_without_ai_and_changed_file_rejected(self):
  doc={'id':'old','content_hash':'abc','text':'公司披露可定位的一段原始文字用于核验'}
  es=[{'swot_type':k if len(k)==1 else None,'tows_type':k if len(k)==2 else None,'evidence_ids':['old'],'supporting_quote':doc['text'],'claim':'研究判断'} for k in q.KEYS]
  local_store.add_record('report',{'company':{'code':'09992'},'strategy_coverage':{k:{'count':1} for k in q.KEYS},'collection':{'documents':[doc]},'sections':[{'title':'SWOT 与 TOWS','evidence':es}]})
  for _ in range(3):self.assertEqual(len(q.reusable_strategy('09992',[{**doc,'id':'new'}])),8)
  self.assertFalse(q.reusable_strategy('09992',[{**doc,'content_hash':'changed'}]))
 def test_uploaded_pdf_extracts_pages_instead_of_binary(self):
  from pypdf import PdfWriter
  from main import _read_upload_text
  from types import SimpleNamespace
  w=PdfWriter();w.add_blank_page(width=100,height=100);b=io.BytesIO();w.write(b);b.seek(0)
  from fastapi import HTTPException
  with self.assertRaises(HTTPException):_read_upload_text(SimpleNamespace(file=b,filename='report.pdf'))
if __name__=='__main__':unittest.main()
