import sys
import unittest
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
from upgrade.data_bridge import DEFAULTS, supplement
from upgrade.engine import evaluate
from valuation_review import parameter_evidence


class BasisTests(unittest.TestCase):
    def setUp(self):
        self.stock=dict(code='T',sector='制造',currency='CNY',shares=2,net_income=4,
                        report_date='2025-12-31',fcff=10,net_debt=1)

    def test_missing_default_metadata_and_scenario_separation(self):
        result=evaluate(self.stock,dict(DEFAULTS))
        pe=next(m for m in result['models'] if m['model']=='PE')
        self.assertEqual(pe['evidence'][-1]['origin'],'default')
        bear=pe['scenarios'][0]['inputs']
        self.assertEqual(bear[-1]['origin'],'scenario')
        self.assertEqual(bear[0]['kind'],'情景调整')
        self.assertEqual(pe['scenarios'][1]['inputs'][-1]['origin'],'default')

    def test_company_basis_bound_to_numeric_value(self):
        note={'basis':'company','source':'年报','value':.07,'as_of':'2025-12-31','reason':'销售扩张'}
        result=evaluate(self.stock,{**DEFAULTS,'growth':.07,'evidence':{'growth':note}})
        dcf=next(m for m in result['models'] if m['model']=='DCF')
        growth=next(e for e in dcf['evidence'] if e['key']=='growth')
        self.assertEqual(growth['origin'],'company_note')
        self.assertIn('未独立核验',growth['verification'])
        self.assertNotIn('年报',str(dcf['scenarios'][0]['inputs']))
        stale=parameter_evidence(self.stock,'growth',.09,note)
        self.assertEqual(stale['origin'],'stale')
        self.assertNotEqual(stale['source'],'年报')
        self.assertEqual(parameter_evidence(self.stock,'wacc',.12,{})['origin'],'custom')

    def test_only_dated_bank_reference_can_be_treated_as_historical(self):
        stock=supplement(dict(code='601939',report_date='2025-12-31',currency='CNY'))
        rate=stock['default_assumptions']['sustainable_roe']
        self.assertEqual(parameter_evidence(stock,'sustainable_roe',rate,{})['origin'],'dated_reference')
        stock['user_overrides']=['bank_model_roe']
        self.assertNotEqual(parameter_evidence(stock,'sustainable_roe',rate,{})['origin'],'dated_reference')

    def test_peer_median_excludes_wrong_period_target_duplicates_and_edits(self):
        rows=[dict(code=k,report_date='2025-12-31',value=v) for k,v in zip('ABC',(25,12,17))]
        def result(r, n=17):
            return parameter_evidence(self.stock,'peer_pe',n,{'members':r,'as_of':'2025-12-31'})
        self.assertEqual(result(rows)['origin'],'peer_median')
        self.assertEqual(result(rows,20)['origin'],'stale')
        for bad in [dict(code='T'),dict(code='B'),dict(value=0),dict(report_date='2024-12-31')]:
            self.assertEqual(result([{**rows[0],**bad},*rows[1:]])['origin'],'stale')
        self.assertEqual(result(rows[:2])['origin'],'stale')
