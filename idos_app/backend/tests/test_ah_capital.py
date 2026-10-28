"""Capital/lease regressions: exact scope, no stale arithmetic or fabricated nils."""
import copy
import sys
import unittest
from pathlib import Path
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
from a_capital import extract, derive_bridges
from a_disclosures import supplement, DOCUMENTS
from equity_bridge import ordinary_book, ordinary_income, claims
from financial_derivation import derive
from upgrade.data_bridge import DEFAULTS
from upgrade.engine import evaluate_base
from upgrade.implied_expectations import solve
from data_provider import _to_float


def stock(**kwargs):
    return {'code':'600036','market':'A','currency':'CNY','financial_currency':'CNY',
            'report_date':'2025-12-31','shares':100,'equity':1000,'net_income':100,
            'other_equity_instruments':200,'price':10, **kwargs}


class AHCapitalTests(unittest.TestCase):
    def test_exact_capital_columns_do_not_match_assets_or_debt_subitems(self):
        row=pd.Series({'其他权益工具投资':900,'应付债券-永续债':200,'少数股东权益':0})
        got=extract(row,_to_float,'20251231','fixture')
        self.assertNotIn('other_equity_instruments',got)
        self.assertEqual(got['minority_equity'],0)
        self.assertIsNone(got['debt_components']['应付债券'])

    def test_common_book_deducts_aggregate_once_and_never_minority_again(self):
        s=stock(minority_equity=300,preferred_equity=50,perpetual_equity=150)
        before=copy.deepcopy(s)
        value,_,calculation=ordinary_book(s)
        self.assertEqual(value,8)
        self.assertEqual(calculation['ordinary_equity'],800)
        self.assertEqual(s,before)
        self.assertEqual(ordinary_book({**s,'shares':200})[0],4)
        self.assertEqual(ordinary_book({**s,'equity':1200})[0],10)
        self.assertEqual(ordinary_book({**s,'ordinary_bvps':13.24})[0],13.24)

    def test_common_book_rejects_wrong_currency_units_period_and_negative(self):
        for meta in ({'unit':'百万元'},{'currency':'HKD'},{'observation_period':'2024-12-31'}):
            s=stock(field_provenance={'equity':{'observation_period':'2025-12-31'},'other_equity_instruments':meta})
            with self.assertRaises(ValueError):ordinary_book(s)
        with self.assertRaises(ValueError):ordinary_book(stock(other_equity_instruments=-10))

    def test_pb_models_and_inverse_use_same_common_equity(self):
        s=stock(sector='银行',is_financial=True)
        r=evaluate_base(s,DEFAULTS,locked_route=('银行',['PB','PB-ROE','RIM']))
        self.assertTrue(all(x['status']=='ok' for x in r['models']))
        self.assertEqual(r['models'][0]['value'],8)
        self.assertEqual(r['models'][1]['value'],10)
        for m in ['PB','PB-ROE']:
            result=solve(m,s,DEFAULTS,{},'银行',evaluate_base)
            self.assertEqual(result['status'],'solved')
            self.assertAlmostEqual(result['forward_price'],10,places=4)

    def test_common_profit_and_pe_inverse_deduct_coupon_once(self):
        s=stock(other_equity_distributions=20)
        self.assertEqual(ordinary_income(s)[0],80)
        r=evaluate_base(s,DEFAULTS,locked_route=('一般企业',['PE']))['models'][0]
        self.assertEqual(r['value'],16)
        for m in ['PE','PEG']:
            result=solve(m,s,DEFAULTS,{},'一般企业',evaluate_base)
            self.assertEqual(result['status'],'solved')
            self.assertAlmostEqual(result['forward_price'],10,places=4)

    def test_annexes_require_exact_issuer_period_currency_and_anchors(self):
        for code,doc in DOCUMENTS.items():
            s=stock(code=code,**doc['anchors'])
            before=copy.deepcopy(s)
            got=supplement(code,s)
            for k,(v,_) in doc['facts'].items():
                self.assertEqual(got[k],v)
                self.assertEqual(got['field_provenance'][k]['content_hash'],doc['sha256'])
            for changed in ({'report_date':'2024-12-31'},{'financial_currency':'HKD'},{'equity':1},{'equity':None}):
                blocked=supplement(code,{**s,**changed})
                self.assertTrue(all(k not in blocked for k in doc['facts']))
            self.assertEqual(s,before)

    def test_lease_reinvestment_both_fcff_routes_and_stale_value_removed(self):
        s=stock(cashflow_derivation_method='a_financing_leases',pretax_profit=100,interest_expense=0,
                income_tax_expense=20,operating_ebit=100,normalized_tax_rate=.2,depreciation_amortization=10,
                capex=20,inventory_decrease=0,operating_receivables_decrease=0,operating_payables_increase=0,
                delta_operating_nwc=0,right_of_use_additions=7)
        got=derive(s)
        self.assertEqual(got['fcff'],63)
        self.assertEqual(got['fcff_estimate'],63)
        got.pop('right_of_use_additions')
        missing=derive(got)
        self.assertIsNone(missing['fcff'])
        self.assertIsNone(missing['fcff_estimate'])
        self.assertIn('right_of_use_additions',missing['calculations']['fcff_estimate']['missing'])
        self.assertIsNone(derive({**s,'right_of_use_additions':-1}).get('fcff_estimate'))

    def test_cash_bridge_keeps_unknown_debt_and_never_uses_restricted_cash_twice(self):
        s=stock(cash=1000,cash_for_debt_bridge=600,
                debt_components={'短期借款':100,'长期借款':200,'应付短期债券':None},
                field_provenance={'cash_for_debt_bridge':{'source':'annual','observation_period':'2025-12-31','currency':'CNY','unit':'元'}})
        got=derive_bridges(s)
        self.assertEqual(got['net_debt'],-300)
        self.assertEqual(got['cash'],1000)
        self.assertIsNone(got['debt_components']['应付短期债券'])
        self.assertIn('应付短期债券',got['net_debt_unconfirmed_components'])
        for changed in ({'cash_for_debt_bridge':None},{'cash_for_debt_bridge':-1},{'field_provenance':{}}):
            self.assertNotIn('net_debt',derive_bridges({**got,**changed}))

    def test_equity_bridge_known_claims_once_and_negative_nci_never_ignored(self):
        got=derive_bridges(stock(minority_equity=50,preferred_equity=50,perpetual_equity=150))
        self.assertEqual(got['equity_bridge_adjustment'],250)
        self.assertEqual(claims(got),250)
        with self.assertRaises(ValueError):claims(derive_bridges(stock(minority_equity=-10)))
        missing=derive_bridges(stock(other_equity_instruments=None,minority_equity=50))
        self.assertEqual(missing['equity_bridge_adjustment'],50)
        self.assertIn('other_equity_instruments',missing['equity_bridge_unconfirmed_components'])

    def test_explicit_user_bridge_values_preserved(self):
        s=stock(cashflow_derivation_method='a_financing_leases',net_debt=80,equity_bridge_adjustment=90,
                user_overrides=['net_debt','equity_bridge_adjustment'])
        got=derive(s)
        self.assertEqual(got['net_debt'],80)
        self.assertEqual(got['equity_bridge_adjustment'],90)

    def test_cmb_original_parent_totals_preserved_with_correct_common_values(self):
        s=stock(**DOCUMENTS['600036']['anchors'],shares=25219845601)
        got=supplement('600036',s)
        self.assertAlmostEqual(ordinary_book(got)[0],43.43477,places=4)
        self.assertEqual(ordinary_income(got)[0],143874000000)
        self.assertEqual(got['net_income'],150181000000)
        self.assertEqual(got['equity'],1272875000000)

    def test_displayed_market_multiples_match_forward_common_inputs(self):
        from upgrade.output_contract import attach
        s=stock(other_equity_distributions=20)
        result=evaluate_base(s,DEFAULTS,locked_route=('一般企业',['PB','PE']))
        result=attach(result,s,DEFAULTS,{},evaluate_base)
        self.assertEqual(result['models'][0]['market_metric']['value'],1.25)
        self.assertEqual(result['models'][1]['market_metric']['value'],12.5)


if __name__=='__main__':unittest.main()
