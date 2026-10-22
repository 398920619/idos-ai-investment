import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from financial_quality import build_financial_quality

class FinancialQualityTests(unittest.TestCase):
    def test_missing_consolidated_profit_is_not_replaced_by_parent_profit(self):
        r=build_financial_quality({'ocf':100,'net_income':60,'report_date':'2025','financial_currency':'CNY'})
        self.assertFalse(any(c['id']=='cash_conversion' for c in r['cards']))
        self.assertTrue(any(c['id']=='cash_conversion' for c in r['gaps']))

    def test_inconsistent_period_prevents_cash_comparison(self):
        r=build_financial_quality({'ocf':100,'net_income_consolidated':50,
            'field_provenance':{'ocf':{'period':'2025'},'net_income_consolidated':{'period':'2024'}}})
        self.assertFalse(any(c['id']=='cash_conversion' for c in r['cards']))

    def test_cash_after_capex_keeps_inputs_and_does_not_claim_fcff(self):
        r=build_financial_quality({'ocf':100,'capex':20,'report_date':'2025','financial_currency':'CNY','financial_units':'million'})
        c=next(c for c in r['cards'] if c['id']=='cash_after_capex')
        self.assertEqual(c['value'],80);self.assertEqual(len(c['inputs']),2)
        self.assertIn('不自动等于FCFF',c['interpretation'])

if __name__=='__main__':unittest.main()
