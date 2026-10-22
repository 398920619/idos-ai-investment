import asyncio
import copy
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import local_store
import rolling_forecast as rolling
import dated_macro
import dynamic_economy


def fixture(last_quarter=2):
    quarters=[]
    for year in range(2013,2027):
        for quarter in range(1,5):
            if year==2026 and quarter>last_quarter:continue
            n=(year-2013)*4+quarter-1
            quarters.append({'period':f'{year}Q{quarter}','value':100*(1.02**(n/4)),'published_at':None})
    monthly=[]
    for year in range(2017,2027):
        for month in range(1,13):
            if year==2026 and month>9:continue
            n=(year-2017)*12+month-1
            monthly.append({'period':f'{year}-{month:02}','value':100*(1.03**(n/12)),'published_at':None})
    def source(rows):return {'rows':rows,'source':'https://example.org/official-fixture','fetched_at':'2026-10-20T00:00:00+00:00','vintage':'latest fixture','status':'live'}
    cn_gdp=source([{'period':r['period']+'（累计同比）','value':float(4+int(r['period'][-1])*.2)} for r in quarters])
    cn_cpi=source([{'period':r['period'],'value':2.0} for r in monthly])
    us_gdp=source(quarters);us_gdp['level_rows']=copy.deepcopy(quarters)
    us_cpi=source([]);us_cpi['level_rows']=monthly
    return {'dated_china':{'GDP':cn_gdp,'CPI':cn_cpi},'dated_us':{'美国实际GDP水平（季调折年）':us_gdp,'美国总体CPI（未季调同比）':us_cpi}}


class RollingForecastTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup)
        p=patch.object(local_store,'DB',Path(directory.name)/'research.sqlite3');p.start();self.addCleanup(p.stop)

    def build(self, data=None, **kwargs):
        return rolling.build(data or fixture(),as_of=date(2026,10,20),**kwargs)

    def test_current_year_full_path_and_three_annual_views(self):
        result=self.build(persist=False)
        self.assertEqual(len(result['series']),4)
        for series in result['series']:
            self.assertEqual([r['year'] for r in series['annual']],[2026,2027,2028])
            if series['frequency']=='quarterly':
                self.assertEqual([r['period'] for r in series['current_year']],['2026Q1','2026Q2','2026Q3','2026Q4'])
                self.assertEqual([r['status'] for r in series['current_year']],['observed','observed','ended_estimate','current_estimate'])
                self.assertEqual(len(series['path']),12)
                self.assertEqual(series['path'][0]['period'],'2026Q3')
            else:
                self.assertEqual(len(series['current_year']),12)
                self.assertEqual(len(series['path']),36)
        gdp=next(s for s in result['series'] if s['id']=='us_gdp')
        self.assertAlmostEqual(gdp['annual'][0]['value'],2.0,places=8)
        cpi=next(s for s in result['series'] if s['id']=='us_cpi')
        self.assertAlmostEqual(cpi['annual'][0]['value'],3.0,places=8)
        self.assertAlmostEqual(cpi['annual'][0]['december_yoy'],3.0,places=8)

    def test_annual_gdp_is_not_mean_of_annualized_rates(self):
        series={'id':'us_gdp','frequency':'quarterly','metric':'GDP'}
        levels={f'2025Q{i}':100 for i in range(1,5)}
        levels.update({f'2026Q{i}':v for i,v in enumerate([100,110,120,130],1)})
        actual=set(levels)
        result=rolling._annual(series,{},levels,actual,2026)
        self.assertAlmostEqual(result['value'],15)
        self.assertEqual(result['status'],'observed')

    def test_china_cumulative_full_year_is_q4_not_average(self):
        data=fixture(last_quarter=4)
        result=rolling.build(data,persist=False,as_of=date(2027,1,20))
        china=next(s for s in result['series'] if s['id']=='cn_gdp')
        row=rolling._annual(china,{'2026Q1':1,'2026Q2':2,'2026Q3':3,'2026Q4':4},{},{'2026Q4'},2026)
        self.assertEqual(row['value'],4)
        self.assertNotEqual(row['value'],2.5)
        cpi=next(s for s in result['series'] if s['id']=='cn_cpi')
        self.assertIsNone(cpi['annual'][0]['value'])
        self.assertIsNotNone(cpi['annual'][0]['december_yoy'])

    def test_no_comparable_levels_no_invented_us_annual(self):
        data=fixture();data['dated_us']['美国实际GDP水平（季调折年）']={}
        series=next(s for s in self.build(data,persist=False)['series'] if s['id']=='us_gdp')
        self.assertFalse(series['path'])
        self.assertTrue(all(a['value'] is None for a in series['annual']))

    def test_horizon_validation_training_ends_before_target(self):
        result=self.build(persist=False)
        for series in result['series']:
            for score in series['validation']:
                for point in score['details']:
                    self.assertEqual(dated_macro.next_period(point['training_last_period'],score['horizon'],series['frequency']),point['target_period'])
                    self.assertLess(point['training_last_period'],point['target_period'])
                    self.assertEqual(point['horizon'],score['horizon'])
            self.assertEqual(series['path'][-1]['validation_points'],series['validation'][-1]['points'])

    def test_gap_and_future_data_not_compressed_or_marked_actual(self):
        data=fixture()
        china=data['dated_china']['GDP']['rows']
        data['dated_china']['GDP']['rows']=[r for r in china if r['period']!='2025Q4（累计同比）']+[
            {'period':'2026Q4（累计同比）','value':99}]
        series=next(s for s in self.build(data,persist=False)['series'] if s['id']=='cn_gdp')
        self.assertTrue(series['path'])
        self.assertIsNotNone(series['gap_note'])
        self.assertNotIn(99,[p['value'] for p in series['current_year']])
        self.assertLess(series['parameters']['adjacent_training_pairs'],series['parameters']['training_points']-1)

    def test_same_input_no_new_snapshot_changed_data_preserves_old(self):
        data=fixture();first=self.build(data)
        data['dated_china']['GDP']['fetched_at']='2026-10-20T06:00:00+00:00'
        with patch.object(rolling,'_series_forecast',side_effect=AssertionError('same data should reuse saved forecast')):
            second=self.build(data)
        self.assertEqual(first['record_id'],second['record_id']);self.assertTrue(second['reused'])
        old=rolling.get_record(first['record_id'])
        data['dated_china']['GDP']['rows'][-1]['value']+=.1
        third=self.build(data)
        self.assertNotEqual(first['record_id'],third['record_id'])
        self.assertEqual(rolling.get_record(first['record_id']),old)
        self.assertEqual(len(local_store.records(rolling.FORECAST_KIND)),2)
        self.assertEqual(len(local_store.records(rolling.OBSERVATION_KIND)),2)
        self.assertEqual(third['history_comparison']['previous_id'],first['record_id'])
        self.assertTrue(third['realized_evaluation']['revisions'])

    def test_evaluate_only_predictions_saved_before_local_observation(self):
        first=self.build(fixture(last_quarter=2))
        self.assertEqual(first['realized_evaluation']['point_count'],0)
        second=self.build(fixture(last_quarter=3))
        points=second['realized_evaluation']['points']
        self.assertTrue(points)
        self.assertTrue(all(p['period']=='2026Q3' for p in points))
        self.assertTrue(all(p['generated_at']<p['first_seen_at'] for p in points))
        self.assertTrue(all(p['forecast_id']==first['record_id'] for p in points))
        self.assertIn('官方初值',second['realized_evaluation']['note'])

    def test_stale_values_never_generate_live_forecasts(self):
        data=fixture();data['dated_china']['GDP']['status']='stale_cache'
        china=next(s for s in self.build(data,persist=False)['series'] if s['id']=='cn_gdp')
        self.assertFalse(china['path']);self.assertEqual(china['current_year'][0]['status'],'observed')
        self.assertIsNone(china['annual'][0]['value'])

    def test_record_identity_and_no_paid_ai_or_nan(self):
        result=self.build();json.dumps(result,allow_nan=False)
        with self.assertRaises(ValueError):rolling.get_record('not-a-record')
        self.assertIn('不调用AI',result['cost_note'])

    def test_auxiliary_summary_next_period_matches_weighting_horizon(self):
        snap=fixture();snap.update(china={'pmi_hist':[],'bond10y_hist':[]},usa={'bond10y_hist':[]},fx={'usdcny':7})
        result=self.build(snap,persist=False)
        summary=dynamic_economy.build_forecasts(snap,result)
        for row in summary[:4]:self.assertEqual(row['horizon'],1)
        self.assertEqual(summary[0]['target_period'],'2026Q3')

    def test_scheduler_reuses_task_and_stops_truthfully(self):
        async def check():
            clean_state={**rolling._SCHEDULER_STATE,'enabled':False,'running':False,'last_success_at':None,'last_record_id':None,'next_run_at':None}
            with patch.object(rolling,'_SCHEDULER_TASK',None),patch.object(rolling,'_SCHEDULER_STATE',clean_state),patch.object(rolling,'refresh_once',return_value={'record_id':'fixture','reused':True}):
                rolling.start_scheduler();first=rolling._SCHEDULER_TASK
                rolling.start_scheduler();self.assertIs(first,rolling._SCHEDULER_TASK)
                for _ in range(20):
                    await asyncio.sleep(.01)
                    if rolling.scheduler_status()['last_success_at']:break
                state=rolling.scheduler_status()
                self.assertTrue(state['enabled']);self.assertEqual(state['last_record_id'],'fixture')
                self.assertIsNotNone(state['next_run_at'])
                await rolling.stop_scheduler()
                self.assertFalse(rolling.scheduler_status()['enabled']);self.assertIsNone(rolling.scheduler_status()['next_run_at'])
        asyncio.run(check())

    def test_reused_forecast_updates_calendar_labels_without_rewriting_history(self):
        first=rolling.build(fixture(),as_of=date(2026,9,20))
        us=next(s for s in first['series'] if s['id']=='us_gdp')
        self.assertEqual(us['path'][0]['status'],'current_estimate')
        saved=rolling.get_record(first['record_id'])
        second=rolling.build(fixture(),as_of=date(2026,10,20))
        # Monthly source observations newer than September 20 are correctly
        # excluded, so isolate reuse by repeating the same quarterly fixture.
        qonly={'dated_china':{'GDP':fixture()['dated_china']['GDP']}}
        a=rolling.build(qonly,as_of=date(2026,9,20));original=rolling.get_record(a['record_id'])
        b=rolling.build(qonly,as_of=date(2026,10,20))
        self.assertEqual(a['record_id'],b['record_id'])
        cn=next(s for s in b['series'] if s['id']=='cn_gdp')
        self.assertEqual(cn['path'][0]['status'],'ended_estimate')
        self.assertEqual(rolling.get_record(a['record_id']),original)
        self.assertEqual(rolling.get_record(first['record_id']),saved)

    def test_missing_us_cpi_index_does_not_erase_yoy_forecast_or_invent_annual(self):
        data=fixture();source=data['dated_us']['美国总体CPI（未季调同比）']
        source['level_rows']=[r for r in source['level_rows'] if r['period']!='2025-10']
        cpi=next(s for s in self.build(data,persist=False)['series'] if s['id']=='us_cpi')
        self.assertEqual(len(cpi['path']),36)
        self.assertIsNone(cpi['annual'][0]['value'])
        self.assertIsNotNone(cpi['annual'][0]['december_yoy'])
        self.assertIn('2026-10', [p['period'] for p in cpi['path'] if 'level' not in p])
        for score in cpi['validation']:
            for p in score['details']:
                self.assertEqual(dated_macro.next_period(p['training_last_period'],p['horizon'],'monthly'),p['target_period'])


if __name__=='__main__':unittest.main()
