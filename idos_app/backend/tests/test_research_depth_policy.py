import json
import sys
import tempfile
import unittest
from pathlib import Path
from datetime import date
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import document_library as library
from global_policy import rank_countries,discover,SOURCES
from free_research import chapter_materials
from research_claims import continuous_quote
from industry_jury import profile,run


class Page:
    def __init__(self,text):self.text=text
    def extract_text(self):
        if self.text is None:raise ValueError('unreadable')
        return self.text


class DepthTests(unittest.TestCase):
    def test_all_pages_including_beyond_old_450_limit_and_failures(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(library,'ROOT',Path(folder)):
            pages=[Page('普通材料') for _ in range(452)]
            quote='竞争优势需要结合产品质量、消费者复购和渠道成本进行核对。'
            pages[450]=Page(quote);pages[1]=Page('');pages[2]=Page(None)
            saved=library.archive(type('Reader',(),{'pages':pages})(),'a'*64)
            self.assertEqual(len(saved['pages']),452)
            self.assertEqual(saved['pages'][1]['status'],'needs_ocr')
            self.assertEqual(saved['pages'][2]['status'],'failed')
            doc={'id':'D','content_hash':'a'*64,'text':'旧摘录'}
            selected=chapter_materials([doc],['行业、竞争与市场边界'])
            self.assertIn(quote,selected[0]['text'])
            self.assertTrue(continuous_quote(quote,[doc]))
            self.assertEqual(library.locate(doc,quote),[451])
    def test_digest_rejects_path_traversal(self):
        with self.assertRaises(ValueError):library.load('../secret')


class PolicyTests(unittest.TestCase):
    def test_fed_html_label_is_kept_and_boj_directories_excluded(self):
        response=type('Response',(),{'content':b'<a href="/newsevents/pressreleases/monetary20260916a.htm">HTML</a>', 'raise_for_status':lambda self:None})()
        with patch('global_policy.requests.get',return_value=response):
            result=discover(SOURCES[0])
        self.assertEqual(len(result['documents']),1)
        response.content=b'<a href="/en/mopo/mpmdeci/state_2026/index.htm">Statements</a><a href="/en/mopo/mpmdeci/mpr_2026/k260918a.pdf">Statement on Monetary Policy</a>'
        with patch('global_policy.requests.get',return_value=response):
            result=discover(SOURCES[2])
        self.assertEqual(len(result['documents']),1)
        self.assertEqual(result['documents'][0]['url_date_hint'],'2026-09-18')
        self.assertIsNone(result['documents'][0]['effective_at'])
    def test_one_year_no_aggregate_no_future_and_weights_sum_one(self):
        codes=['USA','CHN','JPN']+['X'+str(i) for i in range(147)]
        countries=[{'id':c,'name':c,'region':{'id':'EAS'}} for c in codes]+[{'id':'EUU','region':{'id':'NA'}}]
        rows=[{'countryiso3code':c,'date':'2024','value':1000-i} for i,c in enumerate(codes)]
        rows += [{'countryiso3code':'USA','date':'2025','value':99999},{'countryiso3code':'EUU','date':'2024','value':99999}]
        result=rank_countries(rows,countries,date(2026,10,12))
        self.assertEqual(result['year'],'2024')
        self.assertAlmostEqual(sum(c['weight'] for c in result['countries']),1)
        self.assertNotIn('EUU',[c['code'] for c in result['countries']])
        self.assertEqual(result['countries'][0]['gdp'],1000)
    def test_missing_common_year_does_not_fabricate_weights(self):
        with self.assertRaises(ValueError):rank_countries([],[])


class JuryTests(unittest.TestCase):
    def test_sector_specific_and_missing_evidence_no_paid_calls(self):
        self.assertEqual(profile({'basic':{'code':'09992'}})[0],'潮玩与IP消费')
        self.assertEqual(profile({'basic':{'name':'英伟达'}})[0],'半导体与计算基础设施')
        with patch('industry_jury.latest',return_value=None),patch('industry_jury.store.records',return_value=[]),patch('ai_client.structured_chat') as ai:
            output=run({'basic':{'code':'09992'}})
            ai.assert_not_called()
            self.assertEqual(output['jury_meta']['calls'],0)
            self.assertTrue(all(a['confidence'] is None for a in output['output'].values()))


if __name__=='__main__':unittest.main()
