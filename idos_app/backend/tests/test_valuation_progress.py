import copy
import unittest
from hk_reviewed_statements import supplement
from financial_derivation import derive
from test_ah_statements_batch4 import statement
from upgrade.engine import evaluate_base
from upgrade.data_bridge import DEFAULTS
from valuation_progress import enterprise_stage


class ValuationProgressTests(unittest.TestCase):
    def stock(self):
        s=derive(supplement('09988',statement()))
        s.update(market='HK',currency='HKD',valuation_currency='CNY',shares=100,sector='互联网/平台')
        return s

    def test_enterprise_value_never_becomes_per_share_or_clears_missing_status(self):
        s=self.stock();s.update(market='A',currency='CNY')
        result=evaluate_base(s,DEFAULTS)
        row=next(m for m in result['models'] if m['model']=='EV/EBITDA')
        self.assertEqual(row['status'],'missing');self.assertIsNone(row['value'])
        stage=row['enterprise_stage']
        self.assertEqual(stage['value'],951640000000)
        self.assertEqual(stage['unit'],'总额');self.assertFalse(stage['price_comparable'])
        self.assertEqual(stage['bridge_reference']['debt_carrying_subtotal'],259996000000)
        self.assertIsNone(s.get('net_debt'));self.assertIsNone(s.get('finance_lease_additions'))

    def test_unreliable_fx_preserves_original_arithmetic_without_hkd_guess(self):
        stage=enterprise_stage(self.stock(),DEFAULTS)
        self.assertEqual(stage['original_value'],951640000000)
        self.assertIsNone(stage['value'])
        self.assertNotEqual(stage['currency'],'HKD')

    def test_verified_fx_converts_total_once_without_dividing_by_shares(self):
        from test_hk_fx import stock as fx_stock
        fixture=fx_stock();s=self.stock()
        s.update(valuation_fx=fixture['valuation_fx'],as_of=fixture['as_of'])
        before=copy.deepcopy(s);stage=enterprise_stage(s,DEFAULTS)
        self.assertEqual(stage['currency'],'HKD')
        self.assertAlmostEqual(stage['value'],951640000000*1.2)
        self.assertEqual(s,before)
        self.assertEqual(stage['fx_conversion']['date'],'2026-10-23')

    def test_conflicted_or_changed_ebitda_and_invalid_multiple_are_not_exposed(self):
        s=self.stock()
        for change in [{'ebitda':True},{'ebitda':1},{'ebitda':-1},{'ebitda_scope_verified':False},
                       {'calculations':{'ebitda':{'calculated_value':s['ebitda'],'alignment_issues':['wrong period']}}}]:
            self.assertIsNone(enterprise_stage({**s,**change},DEFAULTS))
        for multiple in [None,True,-1,float('inf'),201]:
            self.assertIsNone(enterprise_stage(s,{**DEFAULTS,'peer_ev_ebitda':multiple}))

    def test_sotp_exposes_all_missing_prerequisites_without_using_ebita(self):
        result=evaluate_base(self.stock(),DEFAULTS)
        row=next(m for m in result['models'] if m['model']=='SOTP')
        self.assertEqual(row['status'],'missing');self.assertIsNone(row['value'])
        issues=' '.join(row['missing_conditions'])
        for word in ['EBITA','净债务','总部成本','控股折价']:self.assertIn(word,issues)

    def test_reference_is_period_bound_and_never_overwrites_user_financial_inputs(self):
        s=statement(net_debt=123,user_overrides=['net_debt'])
        result=supplement('09988',s)
        self.assertEqual(result['net_debt'],123)
        self.assertEqual(result['debt_disclosure_reference']['period'],'2026-03-31')
        self.assertNotIn('debt_disclosure_reference',supplement('09988',statement(report_date='2025-03-31')))
        self.assertNotIn('debt_disclosure_reference',supplement('09988',statement(financial_currency='USD')))


if __name__=='__main__':unittest.main()
