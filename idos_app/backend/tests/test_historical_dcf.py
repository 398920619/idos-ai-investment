import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import backtest
import us_historical as history
from unified_valuation import simulate


def anchor(end='2023-12-31',filed='2024-02-20',acc='original',form='10-K',val=100):
    return {'start':end[:4]+'-01-01','end':end,'filed':filed,'accn':acc,'form':form,'val':val}


def payload(rows):
    return {'entityName':'Example','facts':{'us-gaap':{
        'NetCashProvidedByUsedInOperatingActivities':{'units':{'USD':rows}}}}}


class HistoricalDcfTests(unittest.TestCase):
    def test_original_accession_selected_and_future_amendment_excluded(self):
        rows=[anchor(),anchor(filed='2025-02-20',acc='restated',val=999),
              anchor(filed='2024-03-20',acc='amended',form='10-K/A',val=300),
              anchor(end='2024-12-31',filed='2025-02-20',acc='future')]
        selected=history.annual_anchors(payload(rows),3,dt.date(2024,10,5))
        self.assertEqual([r['accn'] for r in selected],['original'])
        self.assertEqual(selected[0]['val'],100)

    def test_requested_calendar_window_is_enforced(self):
        selected=history.annual_anchors(payload([anchor(end='2010-12-31',filed='2011-02-20'),anchor()]),
                                        2,dt.date(2024,10,5))
        self.assertEqual([r['end'] for r in selected],['2023-12-31'])

    def test_enterprise_value_survives_missing_equity_bridge_and_no_fake_returns(self):
        stock={'fcff':100,'report_date':'2023-12-31','financial_currency':'USD',
               'net_debt':None,'shares':None}
        with patch.object(history.sec,'normalize',return_value=stock) as norm:
            result=history.reconstruct('EXAMPLE',years=3,payload=payload([anchor()]),cik=123,
                                       as_of='2024-10-05')
        norm.assert_called_once_with(payload([anchor()]),123,accession='original',
                                     period_end='2023-12-31',as_of='2024-02-20')
        row=result['operating_history'][0]
        self.assertGreater(row['enterprise_value'],0)
        self.assertTrue(all(v is None for v in row['dcf_scenarios'].values()))
        self.assertEqual(result['reconstruction_model'],'DCF')
        self.assertEqual(result['coverage']['enterprise_values'],1)
        self.assertNotIn('metrics',result)
        self.assertNotIn('hit_rate',result)

    def test_locked_dcf_never_falls_back_to_profitable_pe(self):
        stock={'code':'ABC','sector':'科技','net_income':100,'shares':10,'currency':'USD',
               'valuation_currency':'USD','price':20}
        result=simulate(stock,model='DCF',runs=5)
        self.assertEqual(result['model'],'DCF')
        self.assertIsNone(result['scenarios'])
        self.assertIsNone(result['deterministic_value'])
        with patch.object(history,'reconstruct',return_value={'status':'historical_reconstruction'}) as reconstruct:
            backtest.run_backtest('abc',market='US',years=5)
        reconstruct.assert_called_once_with('ABC',years=5)
        with self.assertRaises(ValueError):backtest.run_backtest('ABC',market='US',model='DDM')

    def test_dcf_only_data_cannot_satisfy_ddm_and_unverified_prices_block_strategy(self):
        record={'year':2023,'published_at':'2024-02-20','shares':10,'valuation_currency':'USD',
                'price_basis':'qfq_aligned','fcff':100,'net_debt':0}
        result=backtest._backtest_core('ABC','ABC','USD',[('2024-03-31',10),('2025-03-31',12)],
            [record],10,0,1,0,False,3,12,.15,5,'fixture',model='DDM')
        missing=result['skipped_years'][0]['missing']
        self.assertIn('当年年度每股股息',missing)
        self.assertIn('含拆股与分红的总回报价格核验',missing)
        self.assertNotIn('metrics',result)

    def test_strategy_and_benchmark_share_start_window_and_costs(self):
        record={'year':2023,'published_at':'2024-02-20','shares':10,'valuation_currency':'USD',
                'price_basis':'qfq_aligned','return_basis':'total_return_verified',
                'execution_verified':True,'fcff':100,'net_debt':0}
        bars=[('2010-01-31',1),('2020-01-31',3),('2024-03-31',10),('2024-04-30',11),('2024-05-31',12)]
        mocked={'scenarios':{'p50':100},'model':'DCF'}
        with patch('unified_valuation.simulate',return_value=mocked) as sim:
            result=backtest._backtest_core('ABC','ABC','USD',bars,[record],10,0,1,0,False,
                2,12,.15,5,'fixture',transaction_cost_bps=10)
        self.assertEqual(sim.call_args.kwargs['model'],'DCF')
        self.assertEqual(result['meta']['comparison_start'],'2024-03-31')
        self.assertEqual(result['timeline']['dates'],['2024-03-31','2024-04-30','2024-05-31'])
        self.assertEqual(result['metrics']['cagr_strategy'],result['metrics']['cagr_buyhold'])
        self.assertEqual(result['meta']['transaction_cost_bps_one_way'],10)
        self.assertEqual(result['meta']['annual_risk_free_assumption'],0)


if __name__=='__main__':unittest.main()
