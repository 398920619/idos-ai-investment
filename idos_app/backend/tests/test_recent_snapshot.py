import copy
import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
import local_store
import recent_snapshot
from upgrade import data_bridge


class RecentSnapshotTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(local_store, 'DB', Path(folder)/'records.sqlite3'))
        self.enterContext(patch.object(data_bridge, 'BASE', Path(folder)))
        self.stock = {'code':'00700', 'name':'腾讯控股', 'market':'HK', 'data_source':'live',
                      'price':400, 'shares':100, 'revenue':1000, 'report_date':'2025-12-31',
                      'financial_currency':'CNY', 'currency':'HKD', 'as_of':'2026-10-28 10:00:00',
                      'fetched_at':datetime.now(timezone.utc).isoformat(),
                      'raw_reports':[{'source':'original statement'}]}

    def save(self, stock, key='good'):
        with local_store.connection() as c:
            c.execute('INSERT INTO records VALUES(?,?,?,?,?)',
                      (key,'research_pack',json.dumps({'stock':stock}),local_store.now(),local_store.now()))

    def test_same_snapshot_preserves_old_quote_currency_dates_and_provenance(self):
        self.save(self.stock)
        result=recent_snapshot.recover('00700','接口失败',{'price':500,'shares':110})
        for key in self.stock:self.assertEqual(result[key],self.stock[key])
        self.assertEqual(result['snapshot_recovery']['pack_id'],'good')
        self.assertEqual(result['data_status'],'cached_reference')
        self.assertIn('非本次实时',result['fetch_warning'])
        result['raw_reports'][0]['source']='mutated'
        self.assertEqual(recent_snapshot.recover('00700','fail')['raw_reports'],self.stock['raw_reports'])

    def test_no_cross_period_or_currency_recovery(self):
        self.save(self.stock)
        for current in [{'report_date':'2026-06-30'},{'report_date':'2024-12-31'}, {'financial_currency':'USD'}]:
            self.assertIsNone(recent_snapshot.recover('00700','fail',current))
        self.assertIsNone(recent_snapshot.recover('00939','fail'))

    def test_old_future_user_sample_and_missing_evidence_snapshots_rejected(self):
        invalid=[{'fetched_at':(datetime.now(timezone.utc)-timedelta(hours=25)).isoformat()},
                 {'fetched_at':(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()},
                 {'user_overrides':['shares']},{'field_provenance':{'shares':{'user_supplied':True}}},
                 {'data_source':'sample'},{'raw_reports':[]},{'financial_currency':'UNKNOWN'},
                 {'report_date':None},{'snapshot_recovery':{'pack_id':'prior'}}]
        for i,change in enumerate(invalid):self.save({**self.stock,**change},str(i))
        self.assertIsNone(recent_snapshot.recover('00700','fail'))

    def test_partial_response_recovers_without_overwriting_current_cache(self):
        self.save(self.stock)
        partial={'code':'00700','data_source':'live','price':500,'shares':110,'dps':5}
        with patch.object(data_bridge.subprocess,'run',return_value=subprocess.CompletedProcess([],0,json.dumps(partial),'')):
            result=data_bridge.load_stock('00700','live',refresh=True)
        self.assertEqual(result['price'],400)
        self.assertEqual(result['shares'],100)
        self.assertFalse((data_bridge.BASE/'cache/research-v17-00700.json').exists())

    def test_timeout_recovers_and_valid_refresh_remains_live(self):
        self.save(self.stock)
        with patch.object(data_bridge.subprocess,'run',side_effect=subprocess.TimeoutExpired('worker',65)):
            result=data_bridge.load_stock('00700','live',refresh=True)
        self.assertIn('65',result['fetch_warning'])
        newer={**self.stock,'price':410}
        with patch.object(data_bridge.subprocess,'run',return_value=subprocess.CompletedProcess([],0,json.dumps(newer),'')):
            result=data_bridge.load_stock('00700','live',refresh=True)
        self.assertEqual(result['price'],410)
        self.assertNotIn('snapshot_recovery',result)

    def test_indicators_only_partial_is_retried_and_explained(self):
        partial={'code':'00700','data_source':'live','price':400,'shares':100,'dps':5}
        cache=data_bridge.BASE/'cache/research-v17-00700.json';cache.parent.mkdir();cache.write_text(json.dumps(partial))
        with patch.object(data_bridge.subprocess,'run',return_value=subprocess.CompletedProcess([],0,json.dumps(partial),'')) as worker:
            result=data_bridge.load_stock('00700','live')
        worker.assert_called_once()
        self.assertEqual(result['data_status'],'partial')
        self.assertIn('未取得完整财报',result['fetch_warning'])
        self.assertNotIn('revenue',result)

    def test_provider_timestamp_is_publishable_for_each_market(self):
        import data_provider as dp
        for code, market, currency, fetch in [('601899','A','CNY','fetch_a_fundamentals'),
                                             ('00700','HK','HKD','fetch_hk_fundamentals'),
                                             ('AAPL','US','USD','fetch_us_fundamentals')]:
            with self.subTest(code=code), patch.object(dp,'fetch_quote',return_value={'price':100,'currency':currency}), \
                 patch.object(dp,fetch,return_value={**self.stock,'code':code,'market':market,'currency':currency}), \
                 patch('hk_fx.fetch',return_value={'status':'unavailable'}):
                stock=dp.get_stock_data(code,force_mode='live')
                timestamp=datetime.fromisoformat(stock['fetched_at'])
                self.assertIsNotNone(timestamp.utcoffset())
                data_bridge.publish_stock(stock,require_timestamp=True)

    def test_malformed_saved_records_cannot_hide_a_valid_snapshot(self):
        self.save(self.stock)
        malformed=['not json',json.dumps({'stock':None}),json.dumps({'stock':{**self.stock,'fetched_at':123}}),
                   json.dumps({'stock':{**self.stock,'field_provenance':[]}})]
        with local_store.connection() as c:
            for i,raw in enumerate(malformed):
                c.execute('INSERT INTO records VALUES(?,?,?,?,?)',(f'bad-{i}','research_pack',raw,'9999','9999'))
        result=recent_snapshot.recover('00700','接口失败')
        self.assertEqual(result['snapshot_recovery']['pack_id'],'good')
        self.assertEqual(result['price'],400)

    def test_share_observation_never_borrows_quote_time(self):
        import research_pack
        source={**self.stock,'shares_reported_as_of':'2025-12-31'}
        prepared=data_bridge.supplement(source)
        self.assertEqual(prepared['field_provenance']['shares']['observation_period'],'2025-12-31')
        self.assertNotIn('field_provenance',source)
        source.pop('shares_reported_as_of')
        prepared=data_bridge.supplement(source)
        self.assertIsNone(prepared['field_provenance']['shares']['observation_period'])
        evidence=research_pack.build(prepared)['evidence']
        self.assertIsNone(next(e for e in evidence if e['metric']=='shares')['period'])


if __name__=='__main__':unittest.main()
