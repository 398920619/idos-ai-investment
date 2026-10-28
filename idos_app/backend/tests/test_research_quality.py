import copy
import unittest
from test_ah_statements_batch4 import statement
from hk_reviewed_statements import supplement
from upgrade.engine import evaluate, evaluate_base
from upgrade.data_bridge import DEFAULTS
from upgrade.research_review import earnings, freshness, review


class ResearchQualityTests(unittest.TestCase):
    def stock(self):
        return supplement('09988', statement(revenue=1023670000000, dps=1, sector='互联网'))

    def test_freshness_is_not_a_claim_of_complete_coverage(self):
        self.assertEqual(freshness(self.stock(), '2026-10-28')['status'], 'newer_disclosure')
        for stock, when in [(self.stock(), '2026-08-01'), (dict(self.stock(), code='00700'), '2026-10-28'),
                            (dict(self.stock(), report_date='2026-06-30'), '2026-10-28'),
                            (dict(self.stock(), report_date=None), '2026-10-28')]:
            r = freshness(stock, when)
            self.assertEqual(r['status'], 'unverified'); self.assertFalse(r['records'])

    def test_original_income_reconciliation_and_cash_difference(self):
        q = earnings(self.stock()); b=q['bridge']
        self.assertEqual(sum(r['value'] for r in b[:6]), b[6]['value'])
        self.assertEqual(b[6]['value']+b[7]['value'], b[8]['value'])
        self.assertEqual(b[8]['value']+b[9]['value'], b[10]['value'])
        self.assertEqual(q['cash_difference'], -50724000000)
        self.assertIsNone(q['normalized_profit'])
        self.assertIn('不能直接',q['note'])

    def test_original_reference_never_overwrites_or_crosses_inputs(self):
        for change in [{'report_date':'2025-03-31'},{'financial_currency':'HKD'}, {'net_income':123},
                       {'user_overrides':['ocf']}, {'ordinary_income_adjustment':0}]:
            s=dict(self.stock(), **change); before=copy.deepcopy(s);r=earnings(s)
            self.assertEqual(s,before); self.assertFalse(r['bridge'])

    def test_cash_difference_requires_complete_alignment_not_zero_fill(self):
        s={'report_date':'2026-03-31','financial_currency':'CNY','ocf':10,'capex':20}
        self.assertIsNone(earnings(s)['cash_difference'])
        meta={'period':'2026-03-31','start':'2025-04-01','currency':'CNY','unit':'元','scope':'consolidated'}
        s['field_provenance']={k:dict(meta) for k in ['ocf','capex']}
        self.assertEqual(earnings(s)['cash_difference'],-10)
        s['field_provenance']['capex']['start']='2026-01-01'
        self.assertIsNone(earnings(s)['cash_difference'])
        self.assertIsNone(earnings(dict(s,is_financial=True))['cash_difference'])

    def test_sensitivity_uses_engine_and_never_modifies_inputs(self):
        s=self.stock();a=dict(DEFAULTS,cashflow_factor=1);before=copy.deepcopy((s,a))
        r=evaluate(s,a); q=r['research_review']; pe=next(x for x in q['sensitivity'] if x['model']=='PE')
        self.assertEqual([x['parameter_value'] for x in pe['rows']],[15,20,25])
        for row in pe['rows']:
            expected=evaluate_base(s,dict(a,peer_pe=row['parameter_value']),locked_route=(r['category'],['PE']))['models'][0]
            self.assertEqual(row['value'],expected['value'])
        self.assertEqual((s,a),before)
        self.assertNotIn('DCF',[x['model'] for x in q['sensitivity']])
        plain=evaluate_base(s,a)
        self.assertEqual([(m['model'],m['status'],m['value']) for m in r['models']],[(m['model'],m['status'],m['value']) for m in plain['models']])

    def test_cash_diagnostic_rejects_scaled_units_and_invalid_flow_dates(self):
        s={'report_date':'2025-12-31','financial_currency':'CNY','ocf':100,'capex':20}
        meta={'observation_period':'2025-12-31','start':'2025-01-01','currency':'CNY','unit':'元','scope':'consolidated'}
        for change in [{'unit':'百万元'},{'unit':'亿元'},{'start':'invalid'},
                       {'start':'2026-01-01'},{'start':'2025-12-31'}]:
            with self.subTest(change=change):
                s['field_provenance']={k:{**meta,**change} for k in ('ocf','capex')}
                self.assertIsNone(earnings(s)['cash_difference'])
        for unit in ('元','CNY','units'):
            s['field_provenance']={k:{**meta,'unit':unit} for k in ('ocf','capex')}
            self.assertEqual(earnings(s)['cash_difference'],80)

    def test_effective_base_override_is_used_in_diagnostics(self):
        s=self.stock();a=dict(DEFAULTS,cashflow_factor=1,scenarios={'base':{'stock':{'net_income':100000000000},'assumptions':{'peer_pe':12}}})
        r=evaluate(s,a);q=r['research_review'];pe=next(x for x in q['sensitivity'] if x['model']=='PE')
        self.assertEqual([x['parameter_value'] for x in pe['rows']],[9,12,15])
        self.assertFalse(q['earnings']['bridge'])
        self.assertEqual(q['earnings']['rows'][1]['value'],100000000000)

    def test_invalid_sensitivity_is_visible_and_fx_not_faked(self):
        s=self.stock(); a=dict(DEFAULTS,cost_equity=.025,terminal_growth=.02)
        r=evaluate_base(s,a);r['quote_currency']='HKD'
        q=review(s,a,r,None,evaluate_base)
        ddm=next(x for x in q['sensitivity'] if x['model']=='DDM')
        self.assertIsNone(ddm['rows'][0]['value']);self.assertIsNotNone(ddm['rows'][0]['reason'])
        self.assertIsNone(ddm['quote'])

    def test_report_export_preserves_only_frozen_diagnostics(self):
        from upgrade.research_review import markdown
        from report_reader import _valuation_markdown
        self.assertEqual(markdown(None),[])
        self.assertNotIn('目录比对日期', '\n'.join(_valuation_markdown({'models':[]})))
        r=evaluate(self.stock(),dict(DEFAULTS,cashflow_factor=1)); before=copy.deepcopy(r)
        text='\n'.join(_valuation_markdown(r))
        self.assertIn('利润对账项目',text);self.assertIn('较高参数情景',text)
        self.assertIn('不是 FCFF',text);self.assertEqual(r,before)

if __name__=='__main__':unittest.main()
