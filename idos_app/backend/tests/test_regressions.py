"""离线回归测试：不请求外部行情或付费模型。"""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ['DATA_MODE'] = 'sample'
import data_provider
import valuation
import prefailure
from sample_data import get_sample


class RegressionTests(unittest.TestCase):
    def test_live_failure_never_returns_sample(self):
        with patch.object(data_provider, 'fetch_quote', side_effect=RuntimeError('offline')),patch.object(data_provider,'fetch_a_fundamentals',return_value=None):
            with self.assertRaisesRegex(ValueError, 'live'):
                data_provider.get_stock_data('600519', force_mode='live')
            self.assertEqual(data_provider.get_stock_data('600519', force_mode='auto')['data_source'], 'sample')

    def test_dual_with_different_runs(self):
        result = valuation.run_valuation(get_sample('600519'), {'dcf': {'mc_runs': 200}})
        self.assertEqual(result['model'], 'DUAL')
        self.assertEqual(result['dcf']['inputs']['runs'], result['ddm']['inputs']['runs'])
        self.assertIsNotNone(result['scenarios'])

    def test_growth_override_does_not_change_other_model(self):
        stock = get_sample('600519')
        baseline = valuation.run_valuation(stock)
        result = valuation.run_valuation(stock, {'_force_growth': 'dcf', 'dcf': {'base_growth_mean': .05}})
        self.assertEqual(baseline['ddm'], result['ddm'])
        self.assertEqual(result['dcf']['inputs']['base_growth_mean'], .05)

    def test_invalid_simulation_inputs(self):
        for overrides in ({'mc_runs': 0}, {'mc_runs': 1000000000}, {'mc_runs': 100.5},
                          {'mc_runs': True}, {'base_growth_std': -1}, {'wacc_mean': float('nan')},
                          {'terminal_growth_low': .1, 'terminal_growth_high': .01}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                valuation.run_valuation(get_sample('600519'), {'dcf': overrides})

    def test_upload_is_passed_once(self):
        stock = get_sample('600519')
        val = valuation.run_valuation(stock)
        with patch.object(prefailure.ai_client, 'chat', return_value='report') as chat:
            prefailure.generate_idos_report(stock, val, extra_context='独特的上传材料')
            chat.assert_called_once()
            self.assertIn('独特的上传材料', chat.call_args.args[1])

    def test_sample_results_are_reproducible(self):
        stock = get_sample('600519')
        self.assertEqual(valuation.run_valuation(stock), valuation.run_valuation(stock))

    def test_analyze_upload_and_recompute_errors(self):
        from fastapi.testclient import TestClient
        import main
        with patch('rolling_forecast.start_scheduler'), TestClient(main.app) as client, \
             patch.object(main.data_provider, 'get_stock_data', return_value=get_sample('600519')), \
             patch('company_research.company_report', return_value={'markdown': 'ok'}) as report, \
             patch.object(main.ll, 'build_learning_context', return_value={}):
            response = client.post('/api/stock/analyze', data={'code': '600519', 'include_prefailure': 'false'},
                                   files={'file': ('notes.txt', '上传样例'.encode(), 'text/plain')})
            self.assertEqual(response.status_code, 200, response.text)
            report.assert_called_once()
            self.assertIn('上传样例', report.call_args.args[0]['supplemental_text'])
            for body in ([], {'code': '600519', 'params': {'mc_runs': 0}}):
                response = client.post('/api/stock/recompute', json=body)
                self.assertEqual(response.status_code, 400, response.text)


if __name__ == '__main__':
    unittest.main()
