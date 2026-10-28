"""A/H availability regressions from the October live review; no external IO."""
import io
import json
import sys
import subprocess
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
import data_provider as dp
import test_data_units
from upgrade.engine import evaluate_base
from upgrade.data_bridge import DEFAULTS


class AHBatchOneTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(dp.time, 'sleep'))

    def hk(self, columns):
        ak = Mock()
        ak.stock_financial_hk_report_em.return_value = pd.DataFrame()
        ak.stock_hk_financial_indicator_em.return_value = pd.DataFrame([columns])
        ak.stock_hk_dividend_payout_em.return_value = pd.DataFrame()
        ak.stock_hk_company_profile_em.return_value = pd.DataFrame()
        with patch.object(dp, '_lazy_akshare', return_value=ak), patch.object(dp, '_dc_get', return_value=[]):
            return dp.fetch_hk_fundamentals('01234')

    def test_percent_negative_small_zero_and_boundary_use_declared_unit(self):
        for value in [-2.918003046304, .998798787778, .5, 0, 1, 9.97, 150]:
            with self.subTest(value=value):
                stock = self.hk({'股东权益回报率(%)':value, '派息比率(%)':.5})
                self.assertAlmostEqual(stock['roe'], value, places=5)
                self.assertEqual(stock['payout_ratio'], .005)
                self.assertEqual(stock['roe_unit'], 'percent')
                self.assertIn('(%)', stock['field_provenance']['roe']['source'])
                self.assertIn('期间未单列', stock['roe_period'])

    def test_unknown_percent_unit_is_not_guessed(self):
        stock = self.hk({'股东权益回报率':.9988, '派息比率':.5})
        self.assertIsNone(stock.get('roe'))
        self.assertIsNone(stock.get('payout_ratio'))
        self.assertTrue(any('单位未明确' in x for x in stock['data_warnings']))
        self.assertEqual(self.hk({'股东权益回报率（％）':-.5})['roe'], -.5)
        self.assertIsNone(dp._hk_safe_pct(.5))
        self.assertEqual(dp._hk_safe_pct(.005, 'fraction'), .5)

    def test_ping_an_equity_alias_used_in_current_and_historical_pb(self):
        ak, _ = test_data_units.DataUnitTests.make_source(self)
        original = ak.stock_financial_report_sina.side_effect
        def statement(stock, symbol):
            frame = original(stock, symbol).copy()
            if symbol == '资产负债表':
                frame = frame.rename(columns={'归属于母公司股东权益合计':'归属于母公司的股东权益合计'})
                frame['所有者权益合计'] = 9999999999999
            return frame
        ak.stock_financial_report_sina.side_effect = statement
        with patch.object(dp, '_lazy_akshare', return_value=ak), patch('raw_evidence.capture', return_value=[]):
            stock = dp.fetch_a_fundamentals('601318')
        self.assertEqual(stock['equity'], 185541965085)
        self.assertEqual(stock['history'][0]['equity'], stock['equity'])
        row = evaluate_base({**stock, 'currency':'CNY', 'is_financial':True, 'sector':'保险'}, DEFAULTS, locked_route=('保险',['PB']))['models'][0]
        self.assertEqual(row['status'], 'ok')
        self.assertAlmostEqual(row['value'], stock['equity']/stock['shares'], places=4)

    def test_quote_502_then_valid_response_recovers_same_security(self):
        error = urllib.error.HTTPError('https://example.test', 502, 'unavailable', None, None)
        raw = 'v_hk09992="100~泡泡玛特~09992~132.9~131.7~132.6~2026/10/26 15:31:13~1.2~0.91~133.9~129.6";'
        with patch.object(dp, '_gtimg_raw', side_effect=[error, raw]) as read:
            result = dp.fetch_quote('09992', 'HK')
        self.assertEqual(read.call_count, 2)
        self.assertEqual(result['name'], '泡泡玛特')
        self.assertEqual(result['price'], 132.9)
        self.assertEqual(result['quote_fetch_attempts'], 2)
        self.assertEqual(result['currency'], 'HKD')

    def test_quote_retry_is_bounded_and_does_not_retry_404(self):
        for status, attempts in [(502,3), (429,3), (404,1), (403,1)]:
            with self.subTest(status=status), patch.object(dp, '_gtimg_raw', side_effect=urllib.error.HTTPError('https://example.test', status, 'failed', None, None)) as read:
                with self.assertRaises(urllib.error.HTTPError):dp.fetch_quote('09992', 'HK')
                self.assertEqual(read.call_count, attempts)

    def test_incomplete_quote_retried_instead_of_replacing_data_with_zero(self):
        with patch.object(dp, '_gtimg_raw', return_value='v_hk09992="";') as read:
            with self.assertRaises(ValueError):dp.fetch_quote('09992', 'HK')
            self.assertEqual(read.call_count, 3)

    def test_shares_recover_with_timeout_and_exact_security(self):
        body = json.dumps({'result':{'data':[{'SECUCODE':'300750.SZ','SECURITY_CODE':'300750',
                                            'END_DATE':'2026-09-24 00:00:00','TOTAL_SHARES':4627249686}]}}).encode()
        with patch.object(dp.urllib.request, 'urlopen', side_effect=[TimeoutError(), io.BytesIO(body)]) as request:
            stock = dp.fetch_a_share_count('300750')
        self.assertEqual(stock['shares'], 4627249686)
        self.assertEqual(stock['shares_as_of'], '2026-09-24')
        self.assertEqual(stock['shares_fetch_attempts'], 2)
        self.assertTrue(all(call.kwargs['timeout']==8 for call in request.call_args_list))

    def test_share_identity_mismatch_never_accepted(self):
        body = json.dumps({'result':{'data':[{'SECUCODE':'600519.SH','SECURITY_CODE':'600519',
                                            'END_DATE':'2026-09-24','TOTAL_SHARES':4627249686}]}}).encode()
        with patch.object(dp.urllib.request, 'urlopen', side_effect=lambda *a,**k:io.BytesIO(body)) as request:
            with self.assertRaisesRegex(ValueError, '身份'):dp.fetch_a_share_count('300750')
            self.assertEqual(request.call_count, 3)

    def test_latest_missing_or_conflicting_shares_does_not_use_older_value(self):
        for rows in ([{'变更日期':'2026-01-01','总股本':None}, {'变更日期':'2025-01-01','总股本':100}],
                     [{'变更日期':'2026-01-01','总股本':100}, {'变更日期':'2026-01-01','总股本':200}],
                     [{'变更日期':'not a date','总股本':100}],
                     [{'变更日期':'2099-01-01','总股本':100}],
                     [{'变更日期':'2026-01-01','总股本':True}]):
            with self.subTest(rows=rows), patch.object(dp, '_a_share_table', return_value=pd.DataFrame(rows)) as read:
                with self.assertRaises(ValueError):dp.fetch_a_share_count('300750')
                self.assertEqual(read.call_count, 3)

    def test_quote_failure_preserves_real_financials_and_missing_price(self):
        error = urllib.error.URLError('offline')
        with patch.object(dp, '_gtimg_raw', side_effect=error) as read, \
             patch.object(dp, 'fetch_hk_fundamentals', return_value={'revenue':100, 'financial_currency':'CNY'}), \
             patch('hk_fx.fetch', return_value={'status':'unavailable'}):
            stock = dp.get_stock_data('09992', force_mode='live')
        self.assertEqual(read.call_count, 3)
        self.assertEqual(stock['revenue'], 100)
        self.assertIsNone(stock['price'])
        self.assertEqual(stock['data_status'], 'partial')
        self.assertEqual(stock['data_source'], 'live')

    def test_us_quote_path_unchanged(self):
        quote = {'price':123,'currency':'USD'}
        with patch.object(dp, 'fetch_us_quote', return_value=quote) as us, patch.object(dp, '_gtimg_raw', side_effect=AssertionError('must not call A/H quote')):
            self.assertEqual(dp.fetch_quote('AAPL','US'), quote)
        us.assert_called_once_with('AAPL')

    def test_ah_partial_cache_retries_without_replacing_frozen_history(self):
        from upgrade import data_bridge as bridge
        for code, version in [('300750','v14'), ('09992','v17')]:
            for missing in ('price','shares',None):
                with self.subTest(code=code, missing=missing), tempfile.TemporaryDirectory() as tmp:
                    base=Path(tmp);(base/'cache').mkdir()
                    good={'code':code, 'data_source':'live', 'price':100, 'shares':1000, 'net_income':500,
                          'report_date':'2025-12-31', 'financial_currency':'CNY',
                          'shares_as_of':'2026-09-24', 'as_of':'2026-10-26'}
                    old=dict(good)
                    if missing:old[missing]=None
                    cache=base/'cache'/f'research-{version}-{code}.json'
                    cache.write_text(json.dumps(old))
                    response=subprocess.CompletedProcess([],0,json.dumps(good),'')
                    with patch.object(bridge,'BASE',base), patch.object(bridge.subprocess,'run',return_value=response) as worker:
                        result=bridge.load_stock(code,mode='live')
                    self.assertEqual(worker.call_count,1 if missing else 0)
                    self.assertEqual(result['price'],100)
                    self.assertEqual(result['shares'],1000)
                    self.assertEqual(result['field_provenance']['shares']['observation_period'],'2026-09-24')
