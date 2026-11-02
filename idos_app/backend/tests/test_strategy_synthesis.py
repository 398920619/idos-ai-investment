import copy
import hashlib
import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import local_store,document_library,strategy_synthesis as synthesis
from upgrade import documents_worker
from report_reader import frozen_view,frozen_markdown

class SynthesisTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
  self.patches=[patch.object(local_store,'DB',self.root/'research.sqlite3'),patch.object(document_library,'ROOT',self.root),patch.object(documents_worker,'CACHE_ROOT',self.root)]
  for p in self.patches:p.start()
  from reportlab.pdfgen.canvas import Canvas
  output=io.BytesIO();c=Canvas(output);c.drawString(30,740,'Primary financial disclosure for the same business and period.');c.showPage();c.drawString(30,740,'Second page is a different scope, with additional explanatory disclosures and accounting policies for audit.');c.save();raw=output.getvalue();digest=hashlib.sha256(raw).hexdigest();(self.root/(digest+'.pdf')).write_bytes(raw)
  self.pdf={'id':'original','title':'Issuer disclosure','provider':'Issuer','published_at':'2026-08-20','url':'https://example.com/original.pdf','content_hash':digest,'format':'pdf','kind':'Official disclosure','observation_period':'2026H1','institution_group':'Issuer','role':'official'}
  raw=b'<html><h1>Public research article</h1><p>21 August 2026</p><p>Alternative explanation for this specific business.</p></html>';digest=hashlib.sha256(raw).hexdigest();(self.root/(digest+'.html')).write_bytes(raw)
  self.html={'title':'Public research article','title_marker':'Public research article','date_marker':'21 August 2026','provider':'Research institution','published_at':'2026-08-21','url':'https://example.org/research','content_hash':digest,'format':'html','kind':'Original public webpage, not a PDF','observation_period':'2026H1 opinion','institution_group':'Research institution','role':'research'}
  common={'scope':'Test scope','mechanism':'Conditional mechanism','alternative':'Alternative remains possible','indicator':'Observable test','falsifier':'Stop if the condition fails'}
  premises=[dict(common,id=key+'1',swot_type=key,claim=key+' limited candidate',evidence_refs=['E1','E2']) for key in 'SWOT']
  action={**common,'tows_type':'SO','claim':'Conditional test, not an achieved result','strategy_refs':['S1','O1'],'evidence_refs':['E1','E2'],'status':'reviewable_candidate','company_action':'Small test','investor_action':'Verify disclosures','cost':'Costs unknown','missing':''}
  self.config={'schema':'strategy-synthesis/1','company_code':'09992','financial_period':'2025-12-31','financial_currency':'CNY','prepared_at':'2026-11-01','sources':{'pdf':self.pdf,'html':self.html},'premises':premises,
   'evidence':[{'id':'E1','source_key':'pdf','page':1,'quote':'Primary financial disclosure for the same business and period.'},{'id':'E2','source_key':'html','page':None,'anchor':'Public research article','quote':'Alternative explanation for this specific business.'}],
   'actions':[action,{**action,'tows_type':'WO','strategy_refs':['W1','O1'],'status':'bridge_pending','missing':'Missing geography and product matching'}],
   'topics':[dict(id='topic',title='Sources disagree',verdict='Unresolved',judgment='Do not silently merge',facts='Issuer figures',support='Opinion',counter='Unknown scope',conditions='Align scope',watch='Same-period evidence',fact_refs=['E1'],support_refs=['E2'],counter_refs=['E2'])], 'source_limits':['No voting by institution count']}
  from research_report import SECTIONS
  self.base={'company':{'code':'09992','name':'Test only','report_date':'2025-12-31','as_of':'2026/10/30 14:00:43'},'version':'base','created_at':'2026-10-30','snapshot':{'stock':{'financial_currency':'CNY'},'assumptions':{'fixed':12}},'valuation':{'models':[],'currency':'HKD'},'sections':[{'title':title,'evidence':[],'questions':[]} for title in SECTIONS],'collection':{'documents':[self.pdf],'failures':[]},'ai':{},'audit_markdown':'Original immutable audit'}
  next(s for s in self.base['sections'] if s['title']=='SWOT 与 TOWS')['evidence']=[{'swot_type':'W','claim':'预付商标注册费增加'}]
  self.cp=patch.object(synthesis,'catalog',return_value=self.config);self.cp.start()
 def tearDown(self):
  self.cp.stop()
  for p in reversed(self.patches):p.stop()
  self.temp.cleanup()
 def test_preserves_original_financials_other_chapters_and_explicit_review_boundaries(self):
  before=copy.deepcopy(self.base);result=synthesis.synthesize(self.base)
  self.assertEqual(before,self.base);self.assertEqual(result['snapshot'],before['snapshot']);self.assertEqual(result['valuation'],before['valuation'])
  self.assertEqual([s for s in result['sections'] if s['title']!='SWOT 与 TOWS'],[s for s in before['sections'] if s['title']!='SWOT 与 TOWS'])
  self.assertFalse(result['strategy_synthesis']['ai_called']);self.assertIn('不能直接证明',result['strategy_synthesis']['retired'][0]['reason'])
  view=frozen_view(result);self.assertFalse(view['strategy_synthesis'].get('superseded'));self.assertIn('No voting',frozen_markdown(view))
 def test_retry_and_concurrent_submissions_are_atomic(self):
  with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(lambda _:synthesis.synthesize(self.base),range(3)))
  self.assertEqual(len({x['version'] for x in results}),1);self.assertEqual(len(local_store.records('report_candidate')),1)
  with local_store.connection() as c:self.assertEqual(c.execute('SELECT count(*) FROM audit').fetchone()[0],1)
  again=synthesis.synthesize(results[0]);self.assertEqual(again['created_at'],results[0]['created_at'])
 def test_changed_review_creates_a_new_immutable_version(self):
  first=synthesis.synthesize(self.base);self.config['topics'][0]['judgment']='Revised bounded judgment';second=synthesis.synthesize(first)
  self.assertNotEqual(first['version'],second['version']);self.assertEqual(first['strategy_synthesis']['topics'][0]['judgment'],'Do not silently merge');self.assertEqual(second['strategy_synthesis']['base_version'],'base')
 def test_pending_bridge_is_visible_but_never_counted_as_a_completed_strategy(self):
  result=synthesis.synthesize(self.base);self.assertEqual(result['strategy_coverage']['WO']['count'],0)
  self.assertEqual(result['strategy_diagnostics']['quadrants']['WO']['status'],'needs_materials');self.assertIn('Missing geography',frozen_markdown(frozen_view(result)))
 def test_later_ai_or_manual_changes_invalidate_the_old_numbering(self):
  result=synthesis.synthesize(self.base);next(s for s in result['sections'] if s['title']=='SWOT 与 TOWS')['evidence'][0]['claim']='Changed premise'
  self.assertTrue(frozen_view(result)['strategy_synthesis']['superseded']);self.assertIn('不得套用',frozen_markdown(frozen_view(result)))
 def test_every_counter_evidence_quote_must_match_its_own_original(self):
  self.config['evidence'][1]['quote']='Invented opposing quotation'
  with self.assertRaises(ValueError):synthesis.synthesize(self.base)
  self.assertEqual(local_store.records('report_candidate'),[])
 def test_wrong_pdf_page_is_rejected(self):
  self.config['evidence'][0]['page']=2
  with self.assertRaises(ValueError):synthesis.synthesize(self.base)
 def test_html_never_gets_a_fake_pdf_page(self):
  self.config['evidence'][1]['page']=1
  with self.assertRaises(ValueError):synthesis.synthesize(self.base)
 def test_tampered_raw_archive_is_rejected(self):
  (self.root/(self.html['content_hash']+'.html')).write_bytes(b'Changed article')
  with self.assertRaises(ValueError):synthesis.synthesize(self.base)
 def test_future_disclosure_is_not_backfilled(self):
  self.pdf['published_at']='2026-11-02'
  with patch.object(documents_worker,'extract_document') as extract:
   with self.assertRaises(ValueError):synthesis.synthesize(self.base)
  extract.assert_not_called()
 def test_provider_mismatch_is_rejected(self):
  self.config['sources']['pdf']={**self.pdf,'provider':'Different issuer'}
  with self.assertRaises(ValueError):synthesis.synthesize(self.base)
 def test_wrong_company_period_or_currency_has_no_side_effects(self):
  for field,value in [('code','00700'),('report_date','2026-06-30')]:
   report=copy.deepcopy(self.base);report['company'][field]=value
   with self.assertRaises(ValueError):synthesis.synthesize(report)
  report=copy.deepcopy(self.base);report['snapshot']['stock']['financial_currency']='HKD'
  with self.assertRaises(ValueError):synthesis.synthesize(report)
  self.assertEqual(local_store.records('report_candidate'),[])
 def test_unknown_topic_reference_and_tows_cross_link_are_rejected(self):
  self.config['topics'][0]['counter_refs']=['missing']
  with self.assertRaises(ValueError):synthesis.synthesize(self.base)
  self.config['topics'][0]['counter_refs']=['E2'];self.config['actions'][0]['strategy_refs']=['W1','O1']
  with self.assertRaises(ValueError):synthesis.synthesize(self.base)
 def test_each_source_keeps_its_own_period_in_reader_and_export(self):
  view=frozen_view(synthesis.synthesize(self.base));item=view['strategy']['S'][0];self.assertEqual([d['observation_period'] for d in item['source_details']],['2026H1','2026H1 opinion'])
  self.assertIn('网页正文定位',frozen_markdown(view));self.assertFalse(item.get('show_original'))
 def test_source_cards_do_not_invent_a_2025_period_for_new_documents(self):
  from strategy_research import source_cards
  doc={**self.html,'id':'source','text':'We operate many retail stores and have a strong brand with customers. Product demand and inventory are constraints for this business. ' * 5,'metadata_only':False}
  cards=source_cards([doc]);self.assertTrue(cards);self.assertTrue(all(c['observation_period']=='2026H1 opinion' for c in cards))
 def test_api_requires_explicit_version_and_local_origin(self):
  from fastapi import FastAPI
  from fastapi.testclient import TestClient
  import report_center
  app=FastAPI();app.include_router(report_center.router);client=TestClient(app)
  with patch('discovery_api.local_origins',return_value=['http://127.0.0.1:8012']),patch.object(report_center,'selected',return_value=self.base):
   headers={'origin':'http://127.0.0.1:8012'}
   self.assertEqual(client.post('/api/report-center/strategy-synthesis',json={'code':'09992'},headers=headers).status_code,400)
   self.assertEqual(client.post('/api/report-center/strategy-synthesis',content='broken',headers=headers).status_code,400)
   self.assertEqual(client.post('/api/report-center/strategy-synthesis',json={'code':'09992','version':'base'},headers={'origin':'https://external.example'}).status_code,403)
   self.assertEqual(client.post('/api/report-center/strategy-synthesis',json={'code':'09992','version':'base'},headers=headers).status_code,200)

 def test_invalid_pending_action_cannot_escape_evidence_validation(self):
  self.config['actions'][1]['evidence_refs']=['missing']
  with self.assertRaises(ValueError):synthesis.synthesize(self.base)
  self.config['actions'][1]['evidence_refs']=['E1'];self.config['actions'][1]['missing']=''
  with self.assertRaises(ValueError):synthesis.synthesize(self.base)
 def test_failed_atomic_archive_publication_preserves_the_previous_file(self):
  archive=self.root/'original.pdf';archive.write_bytes(b'Original complete file')
  with patch.object(documents_worker.os,'replace',side_effect=OSError('isolated write failure')):
   with self.assertRaises(OSError):documents_worker._atomic_cache_write(archive,b'New file')
  self.assertEqual(archive.read_bytes(),b'Original complete file');self.assertEqual(list(self.root.glob('.archive-*')),[])
 def test_verified_cache_reads_do_not_rewrite_the_live_archive(self):
  with patch.object(documents_worker,'_atomic_cache_write',wraps=documents_worker._atomic_cache_write) as write:
   documents_worker.extract_document({**self.pdf,'expected_sha256':self.pdf['content_hash']})
  write.assert_not_called()
 def test_later_financial_or_non_strategy_research_changes_cannot_resolve_to_an_old_candidate(self):
  first=synthesis.synthesize(self.base);revised=copy.deepcopy(first);revised['sections'][0]['evidence']=[{'claim':'New chapter evidence'}];revised['snapshot']['assumptions']['fixed']=13
  second=synthesis.synthesize(revised);self.assertNotEqual(first['version'],second['version']);self.assertEqual(second['sections'][0]['evidence'],revised['sections'][0]['evidence']);self.assertEqual(second['snapshot'],revised['snapshot']);self.assertEqual(synthesis.synthesize(second)['version'],second['version'])
