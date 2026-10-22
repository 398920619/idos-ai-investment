import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from main import app


class HistoricalApiTests(unittest.TestCase):
    def setUp(self):self.client=TestClient(app)

    def test_us_history_explicitly_requests_dcf_and_preserves_blockers(self):
        payload={'status':'historical_reconstruction','reconstruction_model':'DCF','strategy_blockers':['缺少拆股核验'],'operating_history':[]}
        with patch('backtest.run_backtest',return_value=payload) as run:
            response=self.client.post('/api/stock/backtest',json={'code':'NVDA','years':6})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(run.call_args.kwargs['model'],'DCF')
        self.assertEqual(response.json()['strategy_blockers'],['缺少拆股核验'])

    def test_history_invalid_inputs_do_not_reach_provider(self):
        with patch('backtest.run_backtest') as run:
            for body in [[],{'code':'NVDA','years':'not years'},{'code':'NVDA','margin':'NaN'},{'code':'NVDA','model':'PE'}]:
                self.assertEqual(self.client.post('/api/stock/backtest',json=body).status_code,400)
            run.assert_not_called()


if __name__=='__main__':unittest.main()
