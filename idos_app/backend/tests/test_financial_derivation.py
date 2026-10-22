import sys, unittest, copy
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
from financial_derivation import derive
from upgrade.engine import evaluate
from research_report import analytical_rows


class DerivationTests(unittest.TestCase):
    def setUp(self):
        self.stock={'code':'TEST','net_income_consolidated':100,'net_income':60,'income_tax_expense':25,
                    'interest_expense':10,'depreciation_amortization':40,'report_date':'2025-12-31','financial_currency':'CNY'}

    def test_ebitda_uses_consolidated_profit_and_reconciles_without_overwrite(self):
        s={**self.stock,'ebitda':170};before=copy.deepcopy(s);r=derive(s)
        self.assertEqual(r['calculations']['ebitda']['calculated_value'],175)
        self.assertEqual(r['calculations']['ebitda']['difference'],5)
        self.assertEqual(r['ebitda'],170);self.assertEqual(s,before)

    def test_missing_not_zero_and_stale_derived_value_removed(self):
        s=derive(self.stock);self.assertEqual(s['ebitda'],175)
        s['interest_expense']=None;r=derive(s)
        self.assertIsNone(r['ebitda']);self.assertIn('interest_expense',r['calculations']['ebitda']['missing'])
        s['interest_expense']=0;self.assertEqual(derive(s)['ebitda'],165)

    def test_fcff_arithmetic_negative_working_capital_release(self):
        s=derive({**self.stock,'operating_ebit':120,'normalized_tax_rate':.25,'capex':30,'delta_operating_nwc':-5})
        self.assertEqual(s['fcff'],105)
        bad=derive({**self.stock,'operating_ebit':120,'normalized_tax_rate':25,'capex':30,'delta_operating_nwc':-5})
        self.assertIsNone(bad.get('fcff'))

    def test_report_derived_start_is_distinct_from_normalized_fcff(self):
        s=derive({**self.stock,'pretax_profit':125,'capex':30,'inventory_decrease':-4,
                  'operating_receivables_decrease':-3,'operating_payables_increase':2,'shares':10,'net_debt':0})
        self.assertEqual(s['ebit_unadjusted'],135)
        self.assertEqual(s['delta_nwc_cashflow'],5)
        self.assertEqual(s['fcff_estimate'],113)
        self.assertIsNone(s.get('fcff'))
        a={'years':5,'growth':0,'terminal_growth':0,'wacc':.1,'cashflow_basis':'derived'}
        self.assertEqual(evaluate(s,a)['models'][0]['status'],'ok')
        self.assertEqual(evaluate(s,{**a,'cashflow_basis':'strict'})['models'][0]['status'],'missing')

    def test_quote_and_numeric_matching_never_uses_substring_as_numeric_evidence(self):
        from company_research import quote_matches,numeric_tokens
        docs=[{'text':'公司主营业务为装备制造。公司执行严格的资本配置要求。'}]
        self.assertTrue(quote_matches('公司主营业务为装备制造……公司执行严格的资本配置要求',docs))
        self.assertFalse(quote_matches('公司具备世界领先竞争力',docs))
        self.assertFalse(numeric_tokens('收入19亿元').issubset(numeric_tokens('2019年收入100亿元')))
        self.assertEqual(numeric_tokens('1,234,567.00'),numeric_tokens('1234567'))

    def test_default_dcf_never_silently_uses_ocf_minus_capex(self):
        s={'code':'TEST','fcf':100,'shares':10,'net_debt':0}
        a={'years':5,'wacc':.1,'growth':0,'terminal_growth':0}
        self.assertEqual(evaluate(s,a)['models'][0]['status'],'missing')
        self.assertEqual(evaluate(s,{**a,'cashflow_basis':'legacy'})['models'][0]['value'],100)

    def test_profitable_company_can_use_negative_to_positive_path(self):
        s={'code':'TEST','net_income':10,'shares':10,'net_debt':0}
        a={'wacc':.1,'terminal_growth':0,'future_shares':10,'funding_basis':'假设授信覆盖现金缺口',
           'fcff_path':[{'year':1,'fcff':-10,'source':'项目投入假设'},{'year':2,'fcff':20,'source':'项目回款假设'}]}
        m=evaluate(s,a)['models'][0]
        self.assertEqual(m['model'],'路径DCF');self.assertEqual(m['status'],'ok')
        self.assertAlmostEqual(m['value'],(-10/1.1+20/1.1**2+200/1.1**2)/10,places=4)

    def test_negative_cashflow_generates_conditional_not_fabricated_swot(self):
        rows=analytical_rows({'ocf':10,'capex':30,'financial_currency':'CNY'})
        self.assertTrue(any(r.get('swot_type')=='W' for r in rows))
        self.assertTrue(any('尚未被本快照证实' in r['claim'] for r in rows))
        self.assertFalse(any(r.get('swot_type') in ('S','O') for r in rows))

if __name__=='__main__':unittest.main()
