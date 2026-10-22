import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import valuation, stress
from sample_data import get_sample

class EdgeTests(unittest.TestCase):
    def test_missing_shares_uses_per_share_dividends(self):
        s={**get_sample('600519'),'shares':0}
        r=valuation.run_valuation(s)
        self.assertEqual(r['model'],'DDM')
        self.assertIsNotNone(r['scenarios'])

    def test_no_valuation_base(self):
        s={**get_sample('600519'),'dps':None,'fcf':None,'roe':15}
        self.assertEqual(valuation.run_valuation(s)['model'],'NONE')

    def test_missing_dividends_uses_dcf(self):
        s={**get_sample('600519'),'dps':None}
        self.assertEqual(valuation.run_valuation(s)['model'],'DCF')

    def test_stress_percent_units(self):
        s=get_sample('600519');v=valuation.run_valuation(s)
        r=stress.run_stress(s,v,{'growth':1,'terminal':.5,'wacc':8})
        expected=valuation.run_valuation(s,{'_force_growth':True,'dcf':{'base_growth_mean':.01,'terminal_growth_low':.005,'terminal_growth_high':.005,'wacc_mean':.08},'ddm':{'base_growth_mean':.01,'terminal_growth_low':.005,'terminal_growth_high':.005,'cost_equity_mean':.08}})
        self.assertEqual(r['stressed_scenarios'],expected['scenarios'])

    def test_invalid_price(self):
        for p in [0,-1,float('nan')]:
            with self.assertRaises(ValueError):
                valuation.run_valuation({**get_sample('600519'),'price':p})

    def test_quick_mode_does_not_call_ai(self):
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        import main
        with patch('rolling_forecast.start_scheduler'), TestClient(main.app) as client, patch.object(main.data_provider, 'get_stock_data', return_value=get_sample('600519')), patch.object(main.ll, 'build_learning_context', return_value={}), patch.object(main.pf, 'generate_idos_report') as report, patch.object(main.pf, 'generate_prefailure') as debate:
            response=client.post('/api/stock/analyze',data={'code':'600519','mode':'quick'})
            self.assertEqual(response.status_code,200)
            report.assert_not_called()
            debate.assert_not_called()
