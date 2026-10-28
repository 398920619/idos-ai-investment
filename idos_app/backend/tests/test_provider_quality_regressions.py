"""Provider data-quality regressions; all sources and cache storage are isolated."""
import copy
import datetime
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
import data_provider as dp
import us_disclosures as sec
from upgrade import data_bridge as bridge
from upgrade.engine import evaluate


def dividend(kind='末期', amount='2', *, year='2025', paid='2026-06-01',
             ex='2026-05-01', announced='2026-03-01', currency='港元'):
    return {'财政年度': year, '分配类型': kind, '分红方案': f'每股派{amount}{currency}',
            '发放日': paid, '除净日': ex, '最新公告日期': announced}


class HKDividendQualityTests(unittest.TestCase):
    def aggregate(self, events):
        return dp._hk_dividend_summary(pd.DataFrame(events), '2025', datetime.date(2026, 10, 1))

    def test_annual_sums_regular_deduplicates_and_separates_special(self):
        interim = dividend('中期', '1', paid='2025-10-01', ex='2025-09-01', announced='2025-08-01')
        final = dividend()
        result = self.aggregate([interim, final, dict(final), dividend('特别', '.5'),
                                 dividend('中期', '9', year='2026')])
        self.assertEqual(result['status'], 'available')
        self.assertEqual(result['amount'], 3)
        self.assertEqual(result['currency'], 'HKD')
        self.assertEqual(len(result['events']), 2)
        self.assertEqual(len(result['special_events']), 1)

    def test_latest_revision_selected_without_double_counting(self):
        newer = dividend(amount='3', announced='2026-04-01')
        for rows in ([dividend(), newer], [newer, dividend()]):
            with self.subTest(rows=rows):
                self.assertEqual(self.aggregate(rows)['amount'], 3)
        same_amount_newer = dividend(announced='2026-04-01')
        result = self.aggregate([same_amount_newer, dividend()])
        self.assertEqual(result['events'][0]['announced_at'], '2026-04-01')

    def test_incomplete_or_ambiguous_events_never_become_zero_or_single_annual(self):
        examples = [[], [dividend('中期')], [dividend(paid='')],
                    [dividend(paid='2026-12-01')],
                    [dividend(amount='待定')],
                    [dividend(), dividend('中期', '1', currency='人民币')],
                    [dividend(announced=''), dividend(amount='3', announced='')]]
        for rows in examples:
            with self.subTest(rows=rows):
                result = self.aggregate(rows)
                self.assertEqual(result['status'], 'incomplete')
                self.assertIsNone(result['amount'])
                self.assertTrue(result['issues'])

    def test_cents_and_explicit_zero_are_preserved(self):
        self.assertEqual(self.aggregate([dividend(amount='25', currency='港仙')])['amount'], .25)
        result = self.aggregate([dividend(amount='0')])
        self.assertEqual(result['status'], 'available')
        self.assertEqual(result['amount'], 0)

    def fetch(self, events, financial_currency='港元', ttm=8):
        def statement(values):
            return pd.DataFrame([{'REPORT_DATE': '2025-12-31', 'STD_ITEM_NAME': key,
                                  'AMOUNT': value} for key, value in values.items()])
        ak = Mock()
        ak.stock_financial_hk_report_em.side_effect = [
            statement({'营业额': 10000, '股东应占溢利': 1000}),
            statement({'经营业务现金净额': 1200, '购买物业厂房及设备': 100, '购买无形资产': 20}),
            statement({'股东权益': 5000, '现金及等价物': 1000})]
        ak.stock_hk_financial_indicator_em.return_value = pd.DataFrame([
            {'已发行股本(股)': 100, '每股股息TTM(港元)': ttm}])
        ak.stock_hk_dividend_payout_em.return_value = pd.DataFrame(events)
        ak.stock_hk_company_profile_em.return_value = pd.DataFrame([{'所属行业': '消费'}])
        metadata = [{'REPORT_LIST': [{'REPORT_DATE': '2025-12-31', 'CURRENCY': financial_currency}]}]
        with patch.object(dp, '_lazy_akshare', return_value=ak), \
             patch.object(dp, '_dc_get', return_value=metadata), \
             patch('raw_evidence.capture', return_value=[]), \
             patch('hk_disclosures.supplement', side_effect=lambda code, stock: stock):
            return dp.fetch_hk_fundamentals('01234')

    def test_annual_source_does_not_use_latest_single_payment(self):
        events = [dividend('中期', '99', year='2026'), dividend(),
                  dividend('中期', '1', paid='2025-10-01', ex='2025-09-01')]
        result = self.fetch(events)
        self.assertEqual(result['dps'], 3)
        self.assertEqual(result['dps_ttm'], 8)
        self.assertEqual(result['dps_period'], '2025')
        self.assertEqual(result['field_provenance']['dps']['value'], 3)
        self.assertEqual(result['field_provenance']['dps']['observation_period'], '2025')

    def test_incomplete_annual_keeps_ttm_and_explicit_currency(self):
        result = self.fetch([dividend('中期', '1')], financial_currency='人民币')
        self.assertEqual(result['dps'], 8)
        self.assertEqual(result['dps_period'], 'TTM')
        self.assertEqual(result['dps_currency'], 'HKD')
        self.assertEqual(result['financial_currency'], 'CNY')
        self.assertIsNone(result['dividend_annual']['amount'])
        value = evaluate(dict(result, currency='HKD', price=100), bridge.DEFAULTS)
        ddm = next(model for model in value['models'] if model['model'] == 'DDM')
        self.assertEqual(ddm['status'], 'ok')
        self.assertEqual(ddm['currency'], 'HKD')
        self.assertEqual(value['currency'], 'CNY')
        self.assertTrue(ddm['price_comparable'])
        self.assertIn('TTM', ddm['basis'])
        self.assertEqual(result['financial_units'], '元')


class ProviderAvailabilityTests(unittest.TestCase):
    def fetch(self, quote, fund, mode='live'):
        with patch.object(dp, 'fetch_quote', return_value=quote), \
             patch.object(dp, 'fetch_us_fundamentals', return_value=fund):
            return dp.get_stock_data('AAPL', force_mode=mode)

    def test_all_empty_live_fails_and_auto_is_explicit_sample(self):
        for empty in (None, {}, {'name': 'Apple', 'report_date': '2025-12-31'}):
            with self.subTest(empty=empty):
                with self.assertRaisesRegex(ValueError, '均未取得'):
                    self.fetch(None, empty)
                sample = self.fetch(None, empty, mode='auto')
                self.assertEqual(sample['data_source'], 'sample')
                self.assertEqual(sample['data_status'], 'sample')

    def test_quote_only_is_partial_without_fabricated_financials(self):
        result = self.fetch({'price': 10, 'currency': 'USD'}, None)
        self.assertEqual(result['data_status'], 'partial')
        self.assertTrue(result['data_availability']['quote'])
        self.assertFalse(result['data_availability']['financials'])
        self.assertIsNone(result['fcf_per_share'])

    def test_financial_only_preserves_zero_and_marks_quote_missing(self):
        result = self.fetch(None, {'net_income': 0, 'financial_currency': 'USD'})
        self.assertEqual(result['data_source'], 'live')
        self.assertEqual(result['data_status'], 'partial')
        self.assertFalse(result['data_availability']['quote'])
        self.assertTrue(result['data_availability']['financials'])
        self.assertEqual(result['net_income'], 0)
        self.assertIsNone(result['price'])
        self.assertIsNone(result['market_cap'])

    def test_valid_quote_not_overwritten_by_invalid_fund_quote(self):
        result = self.fetch({'price': 10, 'currency': 'USD'}, {'price': 0, 'net_income': 100})
        self.assertEqual(result['price'], 10)
        self.assertEqual(result['data_status'], 'available')

    def test_per_share_financial_data_alone_is_retained(self):
        result = self.fetch(None, {'eps': 3, 'financial_currency': 'USD'})
        self.assertEqual(result['data_status'], 'partial')
        self.assertEqual(result['eps'], 3)
        self.assertIn('eps', result['data_availability']['financial_fields'])

    def test_invalid_numeric_data_does_not_claim_success(self):
        for price in (True, 0, -1, float('nan'), float('inf')):
            with self.subTest(price=price), self.assertRaises(ValueError):
                self.fetch({'price': price}, {'shares': 0, 'revenue': None})


class BridgeCacheAvailabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.cache = self.base / 'cache' / 'research-v11-AAPL.json'
        self.patch = patch.object(bridge, 'BASE', self.base)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    @staticmethod
    def worker(data):
        return subprocess.CompletedProcess([], 0, json.dumps(data), '')

    def test_empty_worker_rejected_without_writing_cache(self):
        with patch.object(bridge.subprocess, 'run', return_value=self.worker(
                {'code': 'AAPL', 'data_source': 'live', 'price': None})):
            with self.assertRaisesRegex(ValueError, '均为空'):
                bridge.load_stock('AAPL', mode='live')
        self.assertFalse(self.cache.exists())

    def test_invalid_legacy_cache_refetched(self):
        self.cache.parent.mkdir()
        for cached in ('not-json', json.dumps({'code': 'AAPL', 'data_source': 'live'}),
                       json.dumps({'code': 'MSFT', 'data_source': 'live', 'price': 99})):
            with self.subTest(cached=cached):
                self.cache.write_text(cached)
                with patch.object(bridge.subprocess, 'run', return_value=self.worker(
                        {'code': 'AAPL', 'data_source': 'live', 'price': 10, 'currency': 'USD'})) as worker:
                    result = bridge.load_stock('AAPL', mode='live')
                worker.assert_called_once()
                self.assertEqual(result['data_status'], 'partial')
                self.assertEqual(result['price'], 10)

    def test_old_valid_partial_cache_retained_with_recomputed_status(self):
        self.cache.parent.mkdir()
        self.cache.write_text(json.dumps({'code': 'AAPL', 'data_source': 'live',
                                         'net_income': 100, 'data_status': 'available'}))
        with patch.object(bridge.subprocess, 'run') as worker:
            result = bridge.load_stock('AAPL', mode='live')
        worker.assert_not_called()
        self.assertEqual(result['data_status'], 'partial')
        self.assertFalse(result['data_availability']['quote'])
        self.assertEqual(result['net_income'], 100)

    def test_auto_empty_worker_is_sample_never_live(self):
        with patch.object(bridge.subprocess, 'run', return_value=self.worker(
                {'code': 'AAPL', 'data_source': 'live'})):
            result = bridge.load_stock('AAPL', mode='auto')
        self.assertEqual(result['data_source'], 'sample')
        self.assertIn('离线', result['fetch_warning'])
        self.assertFalse(self.cache.exists())


class USShareProvenanceTests(unittest.TestCase):
    def fetch(self, reported, quote=None):
        quote = quote or {'price': 10, 'mcap': 2000, 'currency': 'USD', 'as_of': '2026-10-01'}
        with patch.object(dp, '_fetch_us_eastmoney_quote', return_value=quote), \
             patch.object(dp, '_fetch_us_tencent_quote', return_value=None), \
             patch.object(dp, 'fetch_us_financials', return_value=None), \
             patch.object(sec, 'supplement', return_value=copy.deepcopy(reported)):
            return dp.fetch_us_fundamentals('AAPL')

    def test_reported_shares_and_evidence_remain_synchronized(self):
        evidence = {'value': 100, 'source': 'SEC test filing', 'observation_period': '2025-09-30'}
        result = self.fetch({'report_date': '2025-09-30', 'financial_currency': 'USD',
                             'shares': 100, 'field_provenance': {'shares': evidence}})
        self.assertEqual(result['shares'], 100)
        self.assertEqual(result['shares_reported'], 100)
        self.assertEqual(result['shares_reported_as_of'], '2025-09-30')
        self.assertEqual(result['field_provenance']['shares'], evidence)
        self.assertEqual(result['field_provenance']['shares_reported'], evidence)
        self.assertEqual(result['shares_quote_candidate']['value'], 200)
        self.assertEqual(result['shares_quote_candidate']['status'], 'unverified_not_selected')

    def test_unknown_adr_ratio_does_not_fill_missing_reported_shares(self):
        result = self.fetch({'report_date': '2025-09-30', 'financial_currency': 'CNY', 'net_income': 100})
        self.assertIsNone(result.get('shares'))
        self.assertEqual(result['shares_quote_candidate']['status'], 'unverified_not_selected')

    def test_cross_currency_market_cap_cannot_derive_candidate_shares(self):
        result = self.fetch({'report_date': '2025-09-30', 'shares': 100},
                            {'price': 10, 'mcap': 2000, 'currency': 'USD', 'mcap_currency': 'CNY'})
        self.assertEqual(result['shares'], 100)
        self.assertNotIn('shares_quote_candidate', result)


if __name__ == '__main__':
    unittest.main()
