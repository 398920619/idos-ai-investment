"""Currency, routing and same-engine stress regressions; no provider network calls."""
import copy
import datetime
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
import data_provider as dp
import enhancements
import industry
import learning_loop
import stress
from unified_valuation import simulate
from upgrade.data_bridge import DEFAULTS
from upgrade.engine import evaluate, evaluate_base


def stock(**changes):
    return dict({'code': 'TEST', 'name': '测试公司', 'sector': '消费', 'currency': 'CNY',
                 'financial_currency': 'CNY', 'valuation_currency': 'CNY', 'price': 30,
                 'shares': 100, 'net_income': 50, 'revenue': 500, 'equity': 200,
                 'fcff': 100, 'fcf': 80, 'net_debt': 0, 'is_financial': False}, **changes)


class CurrencyRegressionTests(unittest.TestCase):
    def test_foreign_quote_never_drives_decision_or_alert_and_keeps_value_currency(self):
        s = stock(currency='HKD')
        val = simulate(s, runs=20, dispersion=0)
        self.assertIsNotNone(val['scenarios'])
        self.assertEqual(val['currency'], 'CNY')
        self.assertFalse(val['price_comparable'])
        self.assertIsNone(val['scenarios']['implied_upside_p50'])
        self.assertFalse(enhancements.decision_map(val, s)['available'])
        survival = enhancements.survival_timeline(s, val)
        self.assertEqual(survival['currency'], 'CNY')
        self.assertEqual(survival['base_value'], val['scenarios']['p50'])
        self.assertFalse(any(a['metric'] == '估值透支' for a in learning_loop.threshold_monitor(s, val)))
        card = industry.industry_card({**s, 'eps': 2}, val)
        self.assertIsNone(card['current_pe'])
        self.assertIn('HKD', card['band_note'])

    def test_unknown_currency_blocks_point_simulation_and_reverse_values(self):
        s = stock(financial_currency='UNKNOWN', valuation_currency='UNKNOWN')
        original = copy.deepcopy(s)
        point = evaluate(s, DEFAULTS)
        self.assertFalse(any(m['status'] == 'ok' for m in point['models']))
        self.assertTrue(all(m['market_metric']['value'] is None for m in point['models']))
        val = simulate(s, runs=5)
        self.assertIsNone(val['scenarios'])
        self.assertFalse(val['price_comparable'])
        self.assertEqual(s, original)

    def test_financial_currency_alone_controls_market_metrics(self):
        s = stock(currency='HKD')
        s.pop('valuation_currency')
        r = evaluate(s, DEFAULTS)
        self.assertEqual(r['currency'], 'CNY')
        self.assertFalse(r['price_comparable'])
        self.assertTrue(all(m['market_metric']['value'] is None for m in r['models']))
        self.assertFalse(any(m['reverse_valuation']['status'] == 'solved' for m in r['models']))

    def test_same_currency_price_comparison_still_works(self):
        s = stock()
        val = simulate(s, runs=5, dispersion=0)
        self.assertTrue(val['price_comparable'])
        self.assertTrue(enhancements.decision_map(val, s)['available'])
        self.assertIsNotNone(val['scenarios']['implied_upside_p50'])
        self.assertEqual(industry.industry_card({**s, 'eps': 2}, val)['current_pe'], 15)

    def test_snapshot_trend_requires_matching_valuation_currencies(self):
        s = stock(currency='HKD')
        val = simulate(s, runs=5, dispersion=0)
        for previous_currency in ['HKD', 'UNKNOWN', None]:
            previous = {'p50': 10, 'price': 30, 'payload': json.dumps({'currency': previous_currency})}
            self.assertIsNone(learning_loop.quarterly_recompute('TEST', s, val, previous)['diff'])
        previous = {'p50': 10, 'price': 30, 'payload': json.dumps({'currency': 'CNY'})}
        self.assertIsNotNone(learning_loop.quarterly_recompute('TEST', s, val, previous)['diff'])

    def test_dividends_in_a_different_currency_are_not_mislabeled(self):
        result = evaluate_base(stock(dps=3, dps_currency='USD'), DEFAULTS)
        ddm = next(m for m in result['models'] if m['model'] == 'DDM')
        self.assertEqual(ddm['status'], 'ok')
        self.assertEqual(ddm['currency'], 'USD')
        self.assertEqual(result['currency'], 'CNY')
        self.assertFalse(ddm['price_comparable'])

    def test_yfinance_preserves_reporting_currency_and_missing_currency(self):
        for financial_currency in ['CNY', None]:
            info = {'longName': 'Test', 'currency': 'USD', 'financialCurrency': financial_currency,
                    'sharesOutstanding': 100, 'regularMarketPrice': 10,
                    'netIncomeToCommon': 700, 'totalRevenue': 7000,
                    'totalDebt': 0, 'totalCash': 0}
            fake = types.SimpleNamespace(Ticker=lambda code: types.SimpleNamespace(info=info))
            with patch.dict(sys.modules, {'yfinance': fake}), \
                    patch.object(dp, '_fetch_us_eastmoney_quote', return_value=None), \
                    patch.object(dp, '_fetch_us_tencent_quote', return_value=None), \
                    patch.object(dp, 'fetch_us_financials', return_value=None), \
                    patch('us_disclosures.supplement', return_value={}):
                result = dp.fetch_us_fundamentals('TEST')
            self.assertEqual(result['financial_currency'], financial_currency or 'UNKNOWN')
            val = simulate({**result, 'code': 'TEST'}, runs=5, dispersion=0)
            self.assertFalse(val['price_comparable'])
            if financial_currency:
                self.assertEqual(val['currency'], 'CNY')
                self.assertEqual(val['deterministic_value'], 140)
            else:
                self.assertIsNone(val['scenarios'])

    def test_energy_companies_keep_cashflow_and_enterprise_models(self):
        for code, name in [('600028', '中国石化'), ('601088', '中国神华')]:
            with patch.object(dp, 'fetch_quote', return_value={'price': 10, 'currency': 'CNY', 'name': name}), \
                    patch.object(dp, 'fetch_a_fundamentals', return_value={
                        'sector': '能源/石油', 'net_income': 50, 'fcf': 80, 'fcff': 100,
                        'shares': 100, 'net_debt': 0, 'financial_currency': 'CNY'}):
                s = dp.get_stock_data(code, force_mode='live')
            self.assertFalse(s['is_financial'])
            self.assertEqual(s['fcf'], 80)
            result = evaluate_base(s, DEFAULTS)
            self.assertEqual(next(m for m in result['models'] if m['model'] == 'DCF')['status'], 'ok')
        self.assertTrue(dp._detect_financial('招商银行', '600036'))


class UnifiedStressTests(unittest.TestCase):
    def test_zero_shock_and_identity_factors_match_exactly(self):
        s = stock()
        val = simulate(s, runs=51, seed=17)
        original = copy.deepcopy((s, val))
        for overrides in [{}, {'fcf_mult': 1, 'dps_mult': 1}]:
            r = stress.run_stress(s, val, overrides)
            self.assertTrue(r['available'])
            self.assertEqual(r['baseline_scenarios'], r['stressed_scenarios'])
            self.assertTrue(all(v == 0 for v in r['delta'].values()))
            self.assertEqual(r['simulation']['seed'], 17)
            self.assertEqual(r['simulation']['runs'], 51)
        self.assertEqual((s, val), original)

    def test_growth_and_wacc_use_percent_units_in_shared_calculator(self):
        s = stock()
        val = simulate(s, runs=20, dispersion=0)
        r = stress.run_stress(s, val, {'growth': 1, 'terminal': .5, 'wacc': 8})
        expected = simulate(s, {**val['assumptions'], 'growth': .01, 'terminal_growth': .005, 'wacc': .08},
                            runs=20, dispersion=0, model='DCF')
        self.assertEqual(r['stressed_scenarios'], expected['scenarios'])

    def test_fcff_shock_uses_selected_basis_and_keeps_model(self):
        s = stock()
        val = simulate(s, runs=15, dispersion=0)
        r = stress.run_stress(s, val, {'fcf_mult': .5})
        self.assertEqual(r['stressed_model'], 'DCF')
        self.assertAlmostEqual(r['stressed_scenarios']['p50'], val['scenarios']['p50'] / 2, places=4)
        self.assertEqual(s['fcf'], 80)
        self.assertFalse(stress.run_stress(s, val, {'fcf_mult': 0})['available'])

    def test_explicit_fcff_and_path_bases_are_shocked(self):
        s = stock()
        val = simulate(s, {'fcff': 200}, runs=5, dispersion=0)
        half = stress.run_stress(s, val, {'fcf_mult': .5})
        self.assertAlmostEqual(half['stressed_scenarios']['p50'], val['scenarios']['p50'] / 2, places=4)
        path = {'fcff_path': [{'year': 1, 'fcff': 100, 'source': 'fixture'}],
                'future_shares': 100, 'funding_basis': 'fixture'}
        val = simulate(s, path, runs=5, dispersion=0)
        self.assertEqual(val['model'], '路径DCF')
        half = stress.run_stress(s, val, {'fcf_mult': .5})
        self.assertAlmostEqual(half['stressed_scenarios']['p50'], val['scenarios']['p50'] / 2, places=4)

    def test_base_scenario_and_channel_survive_replay(self):
        s = stock(sector='白酒')
        channel = {'wholesale_price': 80, 'factory_price': 100, 'inventory_days': 30,
                   'contract_liability_yoy': 0, 'source': 'fixture', 'observed_at': str(datetime.date.today())}
        a = {'scenarios': {'base': {'stock': {'fcff': 120}, 'assumptions': {'growth': .1}}}}
        val = simulate(s, a, channel, runs=11, seed=4)
        r = stress.run_stress(s, val, {})
        self.assertEqual(r['baseline_scenarios'], r['stressed_scenarios'])

    def test_different_snapshot_is_rejected(self):
        s = stock()
        val = simulate(s, runs=5, dispersion=0)
        with self.assertRaisesRegex(ValueError, '快照'):
            stress.run_stress({**s, 'price': 31}, val, {})

    def test_cross_currency_stress_keeps_original_currency_without_price_delta(self):
        s = stock(currency='HKD')
        val = simulate(s, runs=5, dispersion=0)
        r = stress.run_stress(s, val, {'fcf_mult': .8})
        self.assertEqual(r['currency'], 'CNY')
        self.assertFalse(r['price_comparable'])
        self.assertIsNone(r['delta']['mos_delta_pct'])
        self.assertIsNone(r['stressed_scenarios']['implied_upside_p50'])

    def test_unavailable_baseline_and_invalid_seed_are_explicit(self):
        s = stock(valuation_currency='UNKNOWN', financial_currency='UNKNOWN')
        r = stress.run_stress(s, simulate(s, runs=5), {})
        self.assertFalse(r['available'])
        self.assertIn('币种', r['reason'])
        with self.assertRaises(ValueError):
            simulate(stock(), seed=True)


if __name__ == '__main__':
    unittest.main()
