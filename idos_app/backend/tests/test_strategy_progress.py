import copy
import unittest
from unittest.mock import patch

from report_reader import frozen_view, frozen_markdown
from report_comparison import compare_reports
from research_quality import strategy_progress, display_gate
from strategy_evidence import margin_lead, product_tables
from strategy_research import source_cards

HEADER='营业收入 营业成本 毛利率 营业收入比上年同期增减 营业成本比上年同期增减 毛利率比上年同期增减'
TABLE=HEADER+'\n分产品\n产品甲 1,000.00 1,200.00 -20.00% -5.00% -2.30% -3.50%\n产品乙 100.00 90.00 10.00% 15.00% 3.40% 4.00%'


def fixture():
    doc={'issuer_code':'TEST','id':'X','kind':'公司原始披露','report_type':'半年度',
         'title':'半年报','reporting_period':'2026-06-30','published_at':'2026-08-20',
         'url':'https://example.com/test.pdf','content_hash':'a'*64,
         'text':'[PDF页 1]\n'+('所有者投入的普通股，其他权益工具持有者投入资\n本。'*24)+'\n[PDF页 16]\n'+TABLE}
    def claim(k,text):
        return {'swot_type':k,'claim':text,'source':doc['url'],'supporting_quote':text,
                'evidence_ids':['X'],'review_status':'reviewed_by_model'}
    rows=[claim('S','光伏产品渠道能力'),claim('O','半导体行业需求回升'),
          {'swot_type':'W','claim':'本地现金流观察','kind':'确定性推导'},
          {'tows_type':'SO','strategy_refs':['S1','O1'],'claim':'跨业务试销'}]
    return {'version':'old','company':{'code':'TEST','name':'测试公司','report_date':'2026-06-30'},
            'created_at':'2026-09-10','collection':{'documents':[doc]},
            'sections':[{'title':'SWOT 与 TOWS','evidence':rows}],
            'quality_gate':{'schema':'research-quality/2','status':'ready_for_review','core_status':'ready_for_review'},
            'strategy_diagnostics':{'quadrants':{k:{'status':'available','evidence_count':1} for k in ('S','W','O','SO')}},
            'ai':{'candidate_claims':[{'swot_type':'W','review_status':'revision_citation_failed'}]}}


class StrategyProgressTests(unittest.TestCase):
    def test_unquoted_observations_and_unrelated_actions_remain_visible_not_usable(self):
        report=fixture();saved=copy.deepcopy(report)
        progress=strategy_progress(report);groups=progress['groups']
        self.assertEqual((progress['visible_groups'],progress['usable_groups']),(4,2))
        self.assertEqual(groups['W']['citation_failed_count'],1)
        self.assertEqual(groups['W']['eligible_rows'],[])
        self.assertIn('业务范围',groups['SO']['reason'])
        self.assertIn('W',groups['WO']['action'])
        self.assertEqual(progress['repair_quadrants'],['S','W','O','T'])
        gate=display_gate(report)
        self.assertEqual(gate['core_status'],'ready_for_review')
        self.assertEqual(gate['status'],'incomplete')
        self.assertEqual(report,saved)

    def test_render_and_exports_keep_lead_separate_from_frozen_claims(self):
        report=fixture();before=copy.deepcopy(report)
        view=frozen_view(report)
        self.assertEqual(view['strategy_margin_lead']['page'],16)
        self.assertEqual(len(view['strategy']['W']),1)
        for full in (True,False):
            output=frozen_markdown(view,include_appendix=full)
            self.assertIn('未计入 W',output)
            self.assertIn('产品甲 毛利率 -20.00%，同比 -3.50 个百分点',output)
            self.assertIn('可引用前提 0 条',output)
            self.assertIn('业务范围不一致',output)
        self.assertEqual(report,before)
        updated=copy.deepcopy(report);updated['version']='new'
        updated['sections'][0]['evidence'][1]['supporting_quote']='光伏产品需求回升'
        result=compare_reports(updated,report)
        self.assertEqual((result['current_usable'],result['baseline_usable']),(3,2))

    def test_reconciled_product_tables_outrank_equity_boilerplate(self):
        report=fixture();doc=report['collection']['documents'][0]
        with patch('document_library.full_text',return_value=doc['text']):
            cards=source_cards([doc],('W',))
        self.assertEqual(cards[0]['quote'],TABLE)
        self.assertTrue(cards[0]['reconciled_product_table'])
        self.assertFalse(any('所有者投入' in c['quote'] for c in cards))
        self.assertEqual(margin_lead(report)['rows'][1]['margin'],10.0)

    def test_wrong_issuer_future_publication_or_unreconciled_table_never_shown(self):
        report=fixture()
        for changes in ({'issuer_code':'OTHER'},{'published_at':'2026-10-25'},{'metadata_only':True}):
            changed=copy.deepcopy(report);changed['collection']['documents'][0].update(changes)
            self.assertIsNone(margin_lead(changed))
        for corrupted in (TABLE.replace('1,200.00','1,100.00'),TABLE.replace(HEADER,''),TABLE.replace('分产品','分行业'),
                          TABLE.replace('1,000.00','1,0\n00.00'),TABLE.replace('-20.00%','20.00%')):
            self.assertFalse(list(product_tables(corrupted)))
