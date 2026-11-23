"""Behavior contracts for faster retrieval; no network or paid model calls."""
import copy,json,sys,threading,unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import strategy_research as strategy
import company_research as company
from upgrade import documents_worker as worker

class SelectionContracts(unittest.TestCase):
 def test_cards_are_byte_for_byte_compatible_with_preoptimization_golden(self):
  data=json.loads((Path(__file__).with_name('fixtures')/'source_cards_legacy_golden.json').read_text())
  before=copy.deepcopy(data['documents']);self.assertEqual(strategy.source_cards(data['documents']),data['expected']);self.assertEqual(data['documents'],before)
 def test_term_boundaries_whitespace_and_multilingual_matching_remain_exact(self):
  cases=[('dependent','Independent directors',False),('dependent','We are\n dependent on one supplier',True),('depend','Independent directors',False),('subsid','The subsidiary is not subsidized by the policy.',True),('subsid','The subsidiary owns property.',False),('subsid','Industry subsidies apply.',True),('AI demand','AI\n  demand is rising',True),('AI demand','retail demand is rising',False),('供應商','供應商依賴需要評估。',True),('供应商','供應商依賴需要評估。',False),('market growth','The market growth-rate is slowing.',True),('users','Our endusers need support.',False)]
  for term,quote,expected in cases:
   with self.subTest(term=term,quote=quote):self.assertEqual(strategy.term_matches(term,quote),expected)
 def test_pattern_cache_is_bounded_and_contains_no_report_state(self):
  for n in range(300):strategy.term_matches('test-term-'+str(n),'Company-specific source text')
  self.assertLessEqual(strategy._term_pattern.cache_info().currsize,256)
 def test_company_source_and_period_cannot_leak_between_calls(self):
  text='Our distribution network improved engagement with customers. Consumer demand is growing. '*20
  a={'id':'A','url':'https://example.test/A','content_hash':'a'*64,'text':text,'title':'A','kind':'公司原文','published_at':'2025-01-01'};b={**a,'id':'B','title':'B','published_at':'2026-01-01'}
  first=strategy.source_cards([a]);second=strategy.source_cards([b]);self.assertTrue(first and second);self.assertTrue(all(c['document_id']=='B' and c['as_of']=='2026-01-01' for c in second));self.assertTrue(all(c['document_id']=='A' for c in first))

class ParallelCollectionContracts(unittest.TestCase):
 def fixture(self,label):return {'title':label,'text':label,'url':'https://example.test/'+label}
 def test_independent_sources_overlap_but_output_order_and_identity_stay_stable(self):
  import research_dossier,public_research
  barrier=threading.Barrier(4,timeout=3);calls=[];lock=threading.Lock()
  def read(label):
   with lock:calls.append(label)
   barrier.wait();return [self.fixture(label)]
  with patch.object(company,'news',side_effect=lambda s:read('news')),patch.object(research_dossier,'collect_comparisons',side_effect=lambda s:{'documents':read('peers')}),patch.object(public_research,'collect',side_effect=lambda s:{'documents':read('public')}),patch.object(company,'filings',side_effect=lambda s:{'documents':read('filings')}),patch.object(company.web,'info',return_value={'configured':False}),patch.object(company.store,'now',return_value='2026-11-02T00:00:00Z'):
   result=company.collect({'code':'09992'})
  self.assertEqual([d['title'] for d in result['documents']],['news','peers','public','filings']);self.assertCountEqual(calls,['news','peers','public','filings']);self.assertTrue(all(d['id'].startswith('D-') for d in result['documents']))
 def test_one_source_failure_keeps_other_documents_and_an_explicit_failure(self):
  import research_dossier,public_research
  with patch.object(company,'news',side_effect=TimeoutError()),patch.object(research_dossier,'collect_comparisons',return_value={'documents':[self.fixture('peers')]}),patch.object(public_research,'collect',return_value={'documents':[self.fixture('public')]}),patch.object(company,'filings',return_value={'documents':[self.fixture('filings')]}),patch.object(company.web,'info',return_value={'configured':False}):result=company.collect({'code':'09992'})
  self.assertEqual([d['title'] for d in result['documents']],['peers','public','filings']);self.assertTrue(any(x['source']=='新闻线索' for x in result['failures']))
 def test_duplicate_source_resolution_is_not_changed_by_completion_order(self):
  import research_dossier,public_research
  a=self.fixture('shared');b={**a,'text':'Later source in original order'}
  with patch.object(company,'news',return_value=[a]),patch.object(research_dossier,'collect_comparisons',return_value={'documents':[]}),patch.object(public_research,'collect',return_value={'documents':[]}),patch.object(company,'filings',return_value={'documents':[b]}),patch.object(company.web,'info',return_value={'configured':False}):result=company.collect({'code':'09992'})
  self.assertEqual(len(result['documents']),1);self.assertEqual(result['documents'][0]['text'],b['text'])
 def test_pdf_reads_overlap_with_source_ordered_checkpoints_and_bound(self):
  import hk_disclosures,free_research
  docs=[self.fixture(str(n)) for n in range(6)];started=threading.Event();lock=threading.Lock();active=0;maximum=0;checkpoints=[]
  def read(item):
   nonlocal active,maximum
   with lock:active+=1;maximum=max(maximum,active)
   try:
    if item['title']=='0':self.assertTrue(started.wait(3))
    else:started.set()
    if item['title'] in ('1','4'):raise ValueError('Isolated source failure '+item['title'])
    return {**item,'text':'Readable original','content_hash':'a'*64}
   finally:
    with lock:active-=1
  with patch.dict(hk_disclosures.DOCUMENTS,{'TEST':docs},clear=True),patch.object(free_research,'directory',return_value=[]),patch.object(worker,'extract_document',side_effect=read):result=worker.run('TEST',lambda state:checkpoints.append(copy.deepcopy(state)))
  self.assertEqual(maximum,2);self.assertEqual([d['title'] for d in result['documents']],[str(n) for n in range(6)]);self.assertEqual(len(checkpoints),7)
  self.assertEqual(checkpoints[1]['pending_documents'],['1','2','3','4','5']);self.assertEqual([f['source'] for f in result['failures']][-2:],['1','4']);self.assertTrue(result['documents'][1]['metadata_only']);self.assertFalse(result['pending_documents'])
 def test_empty_pdf_selection_does_not_start_any_reads(self):
  import hk_disclosures,free_research
  with patch.dict(hk_disclosures.DOCUMENTS,{},clear=True),patch.object(free_research,'directory',return_value=[]),patch.object(worker,'extract_document') as read:
   result=worker.run('TEST')
  read.assert_not_called();self.assertEqual(result['documents'],[])
