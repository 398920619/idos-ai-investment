"""Dated annexes must not conceal missing scope or overwrite user assumptions."""
import copy
import sys
import unittest
from pathlib import Path
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
from cnooc_disclosures import ANCHORS, FACTS, SHA256
from hk_disclosures import supplement as hk_supplement
from hk_financials import capital_expenditure
from financial_derivation import derive
from equity_bridge import ordinary_book
from upgrade.data_bridge import supplement, sample_stock, DEFAULTS
from upgrade.engine import evaluate_base
from unified_valuation import simulate


def cnooc(**changes):
    return dict({'code':'00883', 'report_date':'2025-12-31', 'financial_currency':'CNY',
                 'currency':'HKD', 'market':'HK', 'sector':'石油', 'shares':47529953984,
                 'cashflow_derivation_method':'hk_operating', 'depreciation_amortization':79771000000,
                 'pretax_profit':169639000000, 'income_tax_expense':47491000000,
                 'working_capital_before':261017000000, 'cash_generated_operations':254768000000,
                 **ANCHORS}, **changes)


class DisclosureBatch3Tests(unittest.TestCase):
    def test_capex_aggregate_is_not_added_to_components_and_zero_is_valid(self):
        def get(rows):
            return capital_expenditure(pd.DataFrame(rows, columns=['STD_ITEM_NAME','AMOUNT']))
        self.assertEqual(get([('资本支出',-100),('购建固定资产',80),('购买无形资产',20)]),100)
        self.assertEqual(get([('购建固定资产',0),('购买无形资产',0)]),0)
        self.assertIsNone(get([('购建固定资产',100)]))
        self.assertIsNone(get([('购建固定资产的其他调整',100),('购买无形资产',20)]))

    def test_cnooc_facts_are_dated_normalized_and_do_not_mutate_inputs(self):
        original=cnooc(); before=copy.deepcopy(original)
        got=hk_supplement('00883', original)
        for k,(value,page,_) in FACTS.items():
            self.assertEqual(got[k],value)
            self.assertEqual(got['field_provenance'][k]['unit'],'元')
            self.assertEqual(got['field_provenance'][k]['content_hash'],SHA256)
            self.assertTrue(got['field_provenance'][k]['source'].endswith('#page='+str(page)))
        self.assertEqual(original,before)
        self.assertEqual(got['fcf'],97487000000)
        self.assertEqual(hk_supplement('00883',got),got)
        self.assertIsNone(got.get('net_debt')) # No disguised full bridge.

    def test_cnooc_annex_not_applied_to_wrong_period_currency_or_statement(self):
        for change in [{'report_date':'2026-12-31'},{'financial_currency':'HKD'},
                       {'cash':None},{'cash':1},{'equity':float('nan')}]:
            got=hk_supplement('00883',cnooc(**change))
            self.assertNotIn('capex',got)
            self.assertNotIn('capital_structure_reference',got)
        self.assertNotIn('capex',hk_supplement('01810',cnooc()))

    def test_original_facts_do_not_replace_explicit_values_or_cleared_inputs(self):
        got=hk_supplement('00883',cnooc(capex=123,right_of_use_additions=None,
                                      user_overrides=['capex','right_of_use_additions']))
        self.assertEqual(got['capex'],123)
        self.assertIsNone(got['right_of_use_additions'])
        self.assertNotIn('capex',got['field_provenance'])

    def test_cashflow_recovers_but_material_unresolved_claim_still_blocks_ev(self):
        got=derive(hk_supplement('00883',cnooc()))
        expected=169593000000*(1-47491000000/169639000000)+79771000000-111555000000-1917000000-6249000000
        self.assertAlmostEqual(got['fcff_estimate'],expected,places=2)
        # Even supplying a debt subtotal must not bypass the unhandled obligation.
        got.update(net_debt=-8879000000,equity_bridge_adjustment=2434000000)
        models=evaluate_base(got,DEFAULTS,locked_route=('一般企业',['DCF','EV/EBITDA','PE','PB']))['models']
        for m in models[:2]:
            self.assertEqual(m['status'],'missing')
            self.assertIn('弃置义务',m['reason'])
        self.assertTrue(all(m['status']=='ok' for m in models[2:]))

    def test_ccb_requires_explicit_matching_period(self):
        for date in [None,'2024-12-31','2026-06-30']:
            got=supplement({'code':'00939','report_date':date})
            self.assertNotIn('ordinary_bvps',got)
            self.assertNotIn('bank_model_roe',got)
            self.assertNotIn('bank_model_source',got)
        got=supplement({'code':'00939','report_date':'20251231'})
        self.assertEqual(got['ordinary_bvps'],13.24)
        self.assertEqual(got['financial_currency'],'CNY')
        self.assertNotIn('ordinary_bvps',supplement({'code':'00939','report_date':'2025-12-31','financial_currency':'HKD'}))

    def test_ccb_retains_user_value_and_provenance_across_simulation(self):
        s=sample_stock('00939')
        s.update(ordinary_bvps=20,bank_model_roe=9,user_overrides=['ordinary_bvps','bank_model_roe'])
        s['field_provenance']['ordinary_bvps']={'source':'人工输入','user_supplied':True,'currency':'CNY','unit':'元/股','observation_period':'2025-12-31'}
        before=copy.deepcopy(s)
        got=supplement(s)
        self.assertEqual(got['ordinary_bvps'],20)
        self.assertEqual(got['bank_model_roe'],9)
        self.assertEqual(got['field_provenance']['ordinary_bvps'],s['field_provenance']['ordinary_bvps'])
        result=simulate(s,runs=10,dispersion=0)
        self.assertEqual(s,before)
        self.assertAlmostEqual(result['scenarios']['p50'],17.5,places=3)
        cleared=supplement({**s,'ordinary_bvps':None})
        self.assertIsNone(cleared['ordinary_bvps'])

    def test_explicit_bvps_rejects_known_period_currency_and_unit_conflicts(self):
        for meta in [{'observation_period':'2024-12-31'},{'currency':'HKD'},{'unit':'千元/股'}]:
            s=sample_stock('00939');s['field_provenance']['ordinary_bvps']=meta
            with self.assertRaises(ValueError):ordinary_book(s)

    def test_chat_recomputation_preserves_capital_claims_and_scope_blockers(self):
        import chat_agent
        s=derive(hk_supplement('00883',cnooc(net_debt=0,ebitda=249364000000)))
        request=chat_agent.validate_request({'message':'核对估值','page':{
            'stock':s,'assumptions':DEFAULTS,'dirty':False,'channel':{}}})
        cleaned=request['page']['stock']
        self.assertEqual(cleaned['enterprise_valuation_blockers'],s['enterprise_valuation_blockers'])
        self.assertEqual(cleaned['minority_equity'],2434000000)
        result=chat_agent.execute_tool('current_page',{},request)
        model=next(m for m in result['result']['models'] if m['model']=='EV/EBITDA')
        self.assertNotEqual(model['status'],'ok')
        self.assertIn('弃置义务',model['reason'])


if __name__=='__main__':unittest.main()
