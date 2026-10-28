import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from upgrade.engine import evaluate_base
from upgrade.implied_expectations import solve


class ImpliedExpectationsTests(unittest.TestCase):
    def calc(self, model, stock, assumptions):
        return solve(model, {'sector': '一般', 'currency': 'CNY', 'price': 30, 'shares': 10, **stock}, assumptions, None, '一般', evaluate_base)

    def test_ev_bridge_roundtrip(self):
        r = self.calc('EV/EBITDA', {'ebitda': 50, 'net_debt': 40, 'equity_bridge_adjustment': 60}, {'peer_ev_ebitda': 8})
        self.assertEqual(r['value'], 50)
        self.assertEqual(r['status'], 'solved')
        self.assertEqual(r['forward_price'], 30)

    def test_peg_condition_not_prediction(self):
        r = self.calc('PEG', {'net_income': 10}, {'target_peg': 1.5, 'earnings_growth': .1})
        self.assertAlmostEqual(r['value'], .2)
        self.assertEqual(r['status'], 'solved')
        self.assertNotIn('earnings_growth', r['fixed_assumptions'])

    def test_peg_out_of_domain(self):
        r = self.calc('PEG', {'net_income': 1}, {'target_peg': 1, 'earnings_growth': .1})
        self.assertEqual(r['status'], 'out_of_domain')

    def test_currency_mismatch(self):
        r = self.calc('PE', {'valuation_currency': 'USD', 'net_income': 10}, {'peer_pe': 20})
        self.assertEqual(r['status'], 'missing')

    def test_dcf_roundtrip_and_no_root(self):
        a = {'years': 5, 'growth': .1, 'terminal_growth': .02, 'wacc': .1, 'fcff': 20}
        r = self.calc('DCF', {'net_debt': 0}, a)
        self.assertEqual(r['status'], 'solved')
        self.assertLessEqual(r['relative_error'], .001)
        r = self.calc('DCF', {'net_debt': 0, 'price': 1e9}, a)
        self.assertEqual(r['status'], 'no_root')

    def test_pb_ordinary_equity(self):
        r = self.calc('PB', {'ordinary_bvps': 8}, {'peer_pb': 2})
        self.assertEqual(r['value'], 15)
        self.assertEqual(r['status'], 'solved')

    def test_dcf_negative_lower_equity_still_brackets_positive_price(self):
        a = {'years': 5, 'growth': .08, 'terminal_growth': .02, 'wacc': .09, 'fcff': 163}
        r = self.calc('DCF', {'net_debt': 265, 'equity_bridge_adjustment': 87, 'price': 350, 'shares': 9}, a)
        self.assertEqual(r['status'], 'solved')
        self.assertLessEqual(r['relative_error'], .001)
        low = evaluate_base({'sector':'一般', 'currency':'CNY', 'shares':9, 'net_debt':265, 'equity_bridge_adjustment':87}, {**a, 'growth':-.5}, None, locked_route=('一般',['DCF']))['models'][0]
        self.assertNotEqual(low['status'], 'ok')
