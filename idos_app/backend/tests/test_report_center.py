import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import local_store
import report_center
import report_export
from report_reader import frozen_view, frozen_markdown, display_financial_value, display_date


def report(code='09992', version='frozen-1'):
    return {'company': {'code':code, 'name':'测试公司', 'currency':'HKD', 'report_date':'2025-12-31', 'as_of':'2026-10-01'},
            'version':version, 'created_at':'2026-10-02T00:00:00Z',
            'sections':[{'title':'商业模式与价值链','evidence':[{'claim':'测试研究判断','kind':'AI 基于摘录的研究推论',
                'source':'https://example.com/annual','supporting_quote':'原文测试摘录', 'mechanism':'测试传导',
                'variable':'测试现金流', 'falsifier':'测试失效条件','as_of':'2025FY'}]}],
            'valuation':{'currency':'HKD','models':[{'model':'DCF','value':20,'status':'ok',
                'reverse_valuation':{'label':'预测期 FCFF 增长率','value':.12,'unit':'比例','status':'solved',
                    'forward_price':10,'target_price':10,'relative_error':0,'fixed_assumptions':{'wacc':.1}}}]},
            'collection':{'documents':[{'id':'doc-1','title':'测试年报','url':'https://example.com/annual'}]},
            'ai':{'can_resume':False}}


class ReportCenterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=patch.object(local_store,'DB',Path(self.tmp.name)/'test.db');self.db.start()
    def tearDown(self):
        self.db.stop();self.tmp.cleanup()

    def test_view_does_not_rewrite_snapshot_and_has_eight_questions(self):
        original=report(); before=copy.deepcopy(original)
        view=frozen_view(original)
        self.assertEqual(original,before)
        self.assertEqual(len(view['chapters']),8)
        self.assertEqual(view['chapters'][3]['key'],'management')
        self.assertEqual(view['chapters'][3]['status'],'尚未形成有来源的判断')
        self.assertTrue(view['chapters'][3]['gaps'])
        self.assertEqual(view['chapters'][1]['items'][0]['classification'],'研究推论待核验')
        self.assertEqual(view['view_hash'],frozen_view(copy.deepcopy(original))['view_hash'])

    def test_catalog_deduplicates_versions_but_does_not_hide_candidates(self):
        local_store.add_record('report',report(version='v1'))
        local_store.add_record('report_candidate',report(version='v1'))
        next_report=report(version='v2');next_report['created_at']='2026-10-03T00:00:00Z'
        next_report['ai']['can_resume']=True
        local_store.add_record('report_candidate',next_report)
        item=report_center.catalog()['companies'][0]
        self.assertEqual(item['version_count'],2)
        self.assertEqual(item['versions'][0]['version'],'v2')
        self.assertTrue(item['versions'][0]['can_resume'])

    def test_selection_remains_company_bound_and_has_no_ai_side_effect(self):
        local_store.add_record('report',report())
        with patch('report_center.local_store.add_record') as mutate:
            selected=report_center.selected('09992','frozen-1')
            frozen_view(selected);report_export.html(selected)
            mutate.assert_not_called()
        with self.assertRaises(LookupError):report_center.selected('MSFT','frozen-1')
        with self.assertRaises(ValueError):report_center.selected('../09992','frozen-1')

    def test_html_escapes_untrusted_sources_and_claims(self):
        original=report();original['company']['name']='<script>alert(1)</script>'
        original['sections'][0]['evidence'][0]['claim']='<img src=x onerror=alert(1)>'
        original['sections'][0]['evidence'][0]['source']='javascript:alert(1)'
        output=report_export.html(original).decode()
        self.assertNotIn('<script>',output)
        self.assertNotIn('<img ',output)
        self.assertNotIn('href="javascript:',output)
        self.assertIn('&lt;script&gt;',output)
        self.assertIn('frozen-1',output)

    def test_screen_and_export_share_model_conditions_and_question_content(self):
        original=report();view=frozen_view(original);text=frozen_markdown(view)
        self.assertEqual(text,report_export.markdown(original))
        self.assertIn('预测期 FCFF 增长率：12.00%',text)
        self.assertIn('固定假设 加权资本成本：10.00%',text)
        for chapter in view['chapters']:
            self.assertIn(chapter['question'],text)
        output=report_export.html(original).decode()
        self.assertIn(view['view_hash'],output)
        self.assertIn('测试研究判断',output)
        self.assertTrue(report_export.pdf(original).startswith(b'%PDF'))

    def test_word_is_company_version_bound_and_keeps_clickable_sources(self):
        from docx import Document
        original=report();document=Document(io.BytesIO(report_export.word(original)))
        text='\n'.join(p.text for p in document.paragraphs)
        self.assertIn('frozen-1',text)
        self.assertIn('管理层决策与资本配置记录',text)
        self.assertTrue(any(r.target_ref=='https://example.com/annual' for r in document.part.rels.values()))
        self.assertAlmostEqual(document.sections[0].page_width.mm,210,delta=.1)

    def test_main_export_retains_eight_questions_and_sources_without_raw_appendix(self):
        original=report();original['audit_markdown']='UNIQUE_RAW_AUDIT_APPENDIX'
        main=report_export.markdown(original,scope='main')
        for chapter in frozen_view(original)['chapters']:
            self.assertIn(chapter['question'],main)
        self.assertIn('管理层决策与资本配置记录',main)
        self.assertIn('https://example.com/annual',main)
        self.assertIn('固定假设 加权资本成本',main)
        self.assertNotIn('UNIQUE_RAW_AUDIT_APPENDIX',main)
        self.assertIn('UNIQUE_RAW_AUDIT_APPENDIX',report_export.markdown(original,scope='full'))
        self.assertNotIn('UNIQUE_RAW_AUDIT_APPENDIX',report_export.html(original,scope='main').decode())
        from docx import Document
        document=Document(io.BytesIO(report_export.word(original,scope='main')))
        self.assertNotIn('UNIQUE_RAW_AUDIT_APPENDIX','\n'.join(p.text for p in document.paragraphs))
        with self.assertRaises(ValueError):report_export.markdown(original,scope='unknown')

    def test_multiple_sources_and_financial_display_preserve_original_precision(self):
        original=report()
        original['sections'][0]['evidence'][0]['source']='https://example.com/a；https://example.com/b'
        original['financial_quality']={'cards':[{'title':'金额测试','value':-219374829.3399999,'unit':'元'},
                                               {'title':'比例测试','value':.8294301325998309,'unit':'倍'},
                                               {'title':'百分比测试','value':72.10365976858006,'unit':'%'}]}
        before=copy.deepcopy(original);view=frozen_view(original)
        self.assertEqual(original,before)
        self.assertEqual(len(view['chapters'][1]['items'][0]['source_parts']),2)
        self.assertEqual([c['display_value'] for c in view['financial_quality']['cards']],
                         ['-219,374,829.34 元','0.83倍','72.10%'])
        text=frozen_markdown(view,include_appendix=False)
        self.assertIn('[原始来源 1](https://example.com/a)',text)
        self.assertIn('[原始来源 2](https://example.com/b)',text)
        self.assertIn('-219,374,829.34 元',text)

    def test_quote_currency_never_becomes_financial_currency_without_record(self):
        original=report();context=frozen_view(original)['context']
        self.assertEqual(context['quote_currency'],'HKD')
        self.assertEqual(context['financial_currency'],'未记录')
        original['snapshot']={'stock':{'financial_currency':'CNY','currency':'HKD','valuation_currency':'CNY'}}
        context=frozen_view(original)['context']
        self.assertEqual(context['financial_currency'],'CNY')
        self.assertEqual(display_date('20251231'),'2025-12-31')
        self.assertEqual(display_date('20260923120556'),'2026-09-23 12:05:56')
        self.assertIn('08:00:00',display_date('2026-10-14T00:00:00+00:00'))


if __name__=='__main__':unittest.main()
