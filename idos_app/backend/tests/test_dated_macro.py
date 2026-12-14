import io
from types import SimpleNamespace
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import dated_macro as dm
import dynamic_economy as eco

class DatedMacroTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        patcher=patch.object(dm,'MACRO_CACHE',Path(folder.name));patcher.start();self.addCleanup(patcher.stop)
    def test_calendar_lags_do_not_compress_missing_months(self):
        csv=b'observation_date,CPIAUCNS\n2024-01-01,100\n2024-03-01,120\n2025-01-01,110\n2025-02-01,115\n'
        with patch.object(dm.requests,'get',return_value=SimpleNamespace(content=csv,raise_for_status=lambda:None)):
            r=dm.fred('CPIAUCNS','monthly','yoy')['rows']
            self.assertEqual([x['period'] for x in r],['2025-01'])
            self.assertAlmostEqual(r[0]['value'],10)
        with patch.object(dm.requests,'get',return_value=SimpleNamespace(content=csv,raise_for_status=lambda:None)):
            r=dm.fred('CPIAUCNS','monthly','mom')['rows']
            self.assertEqual([x['period'] for x in r],['2025-02'])
    def test_forward_period_and_rolling_training_split(self):
        self.assertEqual(dm.next_period('2025Q4',2,'quarterly'),'2026Q2')
        self.assertEqual(dm.next_period('2025年12月份',2,'monthly'),'2026-02')
        data={'rows':[{'period':f'{2020+i//12}-{i%12+1:02}','value':float(i),'published_at':None} for i in range(30)],'source':'unit fixture','frequency':'monthly','vintage':'latest test','fetched_at':'test'}
        def predict(train,**kw):return {'forecast':train[-1]+1,'lo':train[-1],'hi':train[-1]+2}
        with patch.object(dm,'china',return_value=data),patch.object(dm,'fred',return_value=data),patch.object(eco,'forecast_indicator',side_effect=predict):
            out=dm.backtest(3)
        self.assertEqual(len(out['indicators']),7)
        for row in out['indicators']:
            self.assertEqual(row['dates'],[x['period'] for x in data['rows'][-3:]])
            self.assertEqual(row['rmse_model'],0)
            for point in row['details']:
                self.assertNotIn(point['target_period'],point['input_periods'])
                self.assertIsNone(point['historical_information_cutoff'])
    def test_failures_never_generate_fake_backtests(self):
        with patch.object(dm,'china',side_effect=TimeoutError),patch.object(dm,'fred',side_effect=TimeoutError):
            out=dm.backtest()
        self.assertEqual(out['indicators'],[])
        self.assertEqual(len(out['errors']),7)
        self.assertTrue(all(x['status']=='unavailable' for x in out['errors']))

    def test_clock_separates_october_cpi_momentum_and_unavailable_yoy(self):
        import macro_trend as mt

        def series(first_month, values):
            return {'frequency': 'monthly', 'rows': [
                {'period': f'2026-{month:02}', 'value': value}
                for month, value in enumerate(values, first_month)]}

        yoy = series(4, [3.81, 4.25, 3.53, 3.36, 3.40, 3.74])
        yoy['level_rows'] = series(9, [336.940, 337.511])['rows']
        mom = series(5, [.10, .01, .01, .43, .61, .35])
        snap = {'usa': {'gdp': 3.4, 'gdp_hist': [2.2, 3.4], 'gdp_periods': ['2026Q2', '2026Q3'],
                        'cpi_yoy': 3.74, 'cpi_hist': [r['value'] for r in yoy['rows']],
                        'cpi_periods': [r['period'] for r in yoy['rows']]},
                'dated_us': {mt.US_CPI_YOY: yoy, mt.US_CPI_MOM: mom}}
        real_trend = mt.trend
        with patch.object(mt, 'trend', side_effect=lambda s: real_trend(s, today=date(2026, 11, 23))):
            clock = mt.clock(snap, 'US')
        self.assertAlmostEqual(clock['growth_change_pp'], 1.2)
        self.assertAlmostEqual(clock['inflation_change_pp'], -.3633333, places=5)
        self.assertIn('同比／环比动量分化', clock['phase_label'])
        self.assertEqual(clock['inflation_yoy_gap']['base_period'], '2025-10')
        readings = {r['label']: r for r in clock['observations']}
        self.assertEqual(readings['总体CPI未季调同比']['period'], '2026-09')
        self.assertEqual(readings['总体CPI季调环比']['period'], '2026-10')

    def test_clock_band_includes_values_at_the_threshold(self):
        from macro_trend import trend
        rows = [{'period': '2026Q2', 'value': 4.7}, {'period': '2026Q3', 'value': 4.6}]
        reading = trend({'frequency': 'quarterly', 'rows': rows}, today=date(2026, 11, 23))
        self.assertEqual(reading['direction'], '横盘')

if __name__=='__main__':unittest.main()
