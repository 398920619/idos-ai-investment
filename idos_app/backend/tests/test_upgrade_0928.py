import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from sample_data import get_sample
from unified_valuation import simulate
from upgrade.engine import evaluate_base
from upgrade.data_bridge import supplement
import dated_macro as dm
import expert_graph as eg
import backtest


class UpgradeTests(unittest.TestCase):
    def test_bank_missing_sector_and_ordinary_equity_basis(self):
        stock=supplement({**get_sample('00939'),'sector':'','name':'中国银行','code':'601988'})
        self.assertEqual(stock['sector'],'银行')
        self.assertTrue(stock['is_financial'])
        bank=supplement({**get_sample('00939'),'report_date':'2025-12-31'})
        result=evaluate_base(bank,bank['default_assumptions'])
        pb=next(m for m in result['models'] if m['model']=='PB')
        self.assertEqual(pb['effective_inputs']['每股净资产'],bank['ordinary_bvps'])

    def test_zero_noise_matches_point_calculator_and_does_not_mutate(self):
        stock=get_sample('600519');before=json.dumps(stock,sort_keys=True)
        s=supplement(stock);point=evaluate_base(s,s['default_assumptions'])
        result=simulate(stock,runs=10,dispersion=0)
        expected=next(m['value'] for m in point['models'] if m['model']==result['model'])
        self.assertAlmostEqual(result['scenarios']['p50'],expected)
        self.assertAlmostEqual(result['scenarios']['p5'],expected)
        self.assertEqual(before,json.dumps(stock,sort_keys=True))

    def test_foreign_quote_preserves_distribution_but_not_price_upside(self):
        stock=get_sample('600519');stock.update(currency='HKD',financial_currency='CNY',valuation_currency='CNY')
        result=simulate(stock,runs=10,dispersion=0)
        self.assertIsNotNone(result['scenarios'])
        self.assertFalse(result['price_comparable'])
        self.assertIsNone(result['scenarios']['implied_upside_p50'])

    def test_seed_is_reproducible_and_bad_counts_rejected(self):
        stock=get_sample('600519')
        self.assertEqual(simulate(stock,runs=12),simulate(stock,runs=12))
        for count in (True,0,10001,1.5):
            with self.assertRaises(ValueError):simulate(stock,runs=count)

    def test_macro_fallback_then_explicitly_stale_cache(self):
        fixture={'rows':[{'period':'2026Q2','value':1.5}],'source':'official test','fetched_at':'2026-09-01','frequency':'quarterly','vintage':'fixture','status':'official_fallback'}
        with tempfile.TemporaryDirectory() as folder,patch.object(dm,'MACRO_CACHE',Path(folder)),patch.object(dm,'_fred_download',side_effect=TimeoutError):
            with patch.object(dm,'_official_fallback',return_value=fixture):
                self.assertEqual(dm.fred('A191RL1Q225SBEA','quarterly','percent')['status'],'official_fallback')
            with patch.object(dm,'_official_fallback',side_effect=TimeoutError):
                stale=dm.fred('A191RL1Q225SBEA','quarterly','percent')
                self.assertEqual(stale['status'],'stale_cache')
                self.assertEqual(stale['fetched_at'],'2026-09-01')

    def test_expert_failure_does_not_invent_ratios_or_votes(self):
        with patch.object(eg.ai_client,'structured_chat',return_value={'output':None,'reason':'offline'}):
            result=eg.run_council({'financials':{}})
        self.assertIsNone(result['decision']['confidence'])
        self.assertIsNone(result['trader']['stop_loss_pct'])
        self.assertFalse(result['llm_used'])
        self.assertTrue(all(a['confidence'] is None for a in result['analysts'].values()))
        self.assertNotIn('0.0%',json.dumps(result,ensure_ascii=False))

    def test_backtest_rejects_current_parameters_as_historical_facts(self):
        result=backtest._backtest_core('test','test','HKD',[('2020-04-01',10),('2021-04-01',12)],
            [{'year':2019,'net_income':100}],100,.3,.5,10,False,5,12,.2,10,'fixture')
        self.assertEqual(result['status'],'insufficient_point_in_time_data')
        self.assertIn('published_at',result['skipped_years'][0]['missing'])
        self.assertNotIn('metrics',result)

if __name__=='__main__':unittest.main()
