"""Historical evidence must never be substituted by today's financial snapshots."""
import datetime as dt
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
import historical_fx as fx
import historical_research as h
import backtest
from hk_historical_sources import TENCENT


def archive(days=('2023-04-05','2024-04-05','2025-04-07','2026-04-08')):
    nodes=''.join(f'<Cube time="{d}"><Cube currency="CNY" rate="7.5"/><Cube currency="HKD" rate="9"/></Cube>' for d in days)
    return fx.parse(('<Envelope xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube>'+nodes+'</Cube></Envelope>').encode())


class HistoricalFXTests(unittest.TestCase):
    def test_never_selects_same_day_or_future_rate(self):
        data=archive(('2025-04-04','2025-04-07','2025-04-08','2026-10-23'))
        r=fx.conversion('CNY','2025-04-08',data)
        self.assertEqual(r['date'],'2025-04-07');self.assertEqual(r['rate'],1.2)
        self.assertEqual(r['source'],fx.SOURCE);self.assertIn('非成交价',r['note'])
        self.assertEqual(fx.conversion('CNY','2025-04-07',data)['date'],'2025-04-04')

    def test_incomplete_stale_future_and_wrong_source_fail_closed(self):
        for data in [archive(('2026-10-23',)),archive(('2025-03-31',)),{'source':'other'},{}]:
            r=fx.conversion('CNY','2025-04-08',data)
            self.assertEqual(r['status'],'unavailable');self.assertNotIn('rate',r)
        data=archive();data['observations']['2025-04-07'].pop('CNY')
        self.assertEqual(fx.conversion('CNY','2025-04-08',data)['status'],'unavailable')
        self.assertEqual(fx.conversion('CNY','2999-01-01',archive())['status'],'unavailable')

    def test_invalid_xml_rates_and_duplicate_dates_rejected(self):
        for rows in ['<Cube currency="HKD" rate="NaN"/>','<Cube currency="HKD" rate="0"/>',
                     '<Cube currency="HKD" rate="9"/><Cube currency="HKD" rate="8"/>']:
            raw=f'<Envelope xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube time="2025-04-07">{rows}</Cube></Envelope>'.encode()
            with self.assertRaises(ValueError):fx.parse(raw)
        with self.assertRaises(ValueError):archive(('2025-04-07','2025-04-07'))
        with self.assertRaises(ValueError):fx.parse(b'<!DOCTYPE x><x/>')
        with self.assertRaises(ValueError):fx.parse(b'<x/>')

    def test_no_mixing_dates_when_latest_observation_lacks_currency(self):
        data=archive(('2025-04-04','2025-04-07'));data['observations']['2025-04-07'].pop('CNY')
        self.assertEqual(fx.conversion('CNY','2025-04-08',data)['status'],'unavailable')
        data['observations']['2025-04-07']['CNY']=True
        self.assertEqual(fx.conversion('CNY','2025-04-08',data)['status'],'unavailable')

    def test_identity_does_not_need_network_and_network_failure_not_estimated(self):
        with patch.object(fx,'fetch',side_effect=AssertionError('HKD must not fetch FX')):
            self.assertEqual(fx.conversion('HKD','2025-04-08')['rate'],1)
        with patch.object(fx,'_cache',None),patch.object(fx.requests,'get',side_effect=TimeoutError):
            r=fx.conversion('CNY','2025-04-08')
        self.assertEqual(r['status'],'unavailable');self.assertNotIn('rate',r)


class HKHistoricalTests(unittest.TestCase):
    def reconstruct(self,code='00700',**kwargs):
        with patch.object(h,'verified_document',return_value=True),patch.object(fx,'fetch',return_value=archive()),\
             patch('hk_fx.fetch',side_effect=AssertionError('no present-day FX')),\
             patch.object(backtest,'get_stock_data',side_effect=AssertionError('no latest stock data')):
            return h.reconstruct(code,as_of=dt.date(2026,10,26),**kwargs)

    def test_tencent_original_shares_dates_and_no_performance(self):
        r=self.reconstruct();rows=r['operating_history']
        self.assertEqual([x['year'] for x in rows],[2022,2023,2024,2025])
        self.assertEqual([x['issued_shares'] for x in rows],[9568738935,9482992820,9224914953,9120235999])
        self.assertEqual([x['dps'] for x in rows],[2.4,3.4,4.5,5.3])
        self.assertEqual([x['published_at'] for x in rows],['2023-04-06','2024-04-08','2025-04-08','2026-04-09'])
        self.assertEqual(r['coverage']['strategy_eligible_years'],0);self.assertNotIn('metrics',r)
        self.assertEqual(r['coverage']['historical_fx_rows'],4)
        self.assertEqual([x['year'] for x in r['skipped_years']],[2018,2019,2020,2021])
        self.assertTrue(all('shares' not in x and x['shares_unit']=='股' for x in rows))
        self.assertEqual(rows[2]['revenue'],660257000000)
        self.assertTrue(all(x['financial_currency']=='CNY' and x['valuation_currency']=='HKD' for x in rows))

    def test_hkd_dividend_never_converted_again(self):
        for row in self.reconstruct()['operating_history']:
            self.assertEqual(row['ddm_scenarios'],row['original_ddm_scenarios'])
            self.assertEqual(row['dividend_fx']['status'],'identity')
            self.assertTrue(all(v is not None for v in row['ddm_scenarios'].values()))

    def test_cny_dividend_converts_final_values_and_preserves_source_financials(self):
        r=self.reconstruct('09992')
        # Fixture dates don't cover these disclosures: no approximate fallback.
        self.assertEqual(r['coverage']['per_share_values'],0)
        self.assertTrue(all(all(v is None for v in row['ddm_scenarios'].values()) for row in r['operating_history']))
        with patch.object(h,'verified_document',return_value=True),patch.object(fx,'fetch',return_value=archive(('2024-04-24','2025-04-22','2026-04-20'))):
            result=h.reconstruct('09992',as_of=dt.date(2026,10,26))
        for row in result['operating_history']:
            for key,value in row['ddm_scenarios'].items():self.assertAlmostEqual(value,row['original_ddm_scenarios'][key]*1.2,places=3)
            self.assertEqual(row['dividend_currency'],'CNY')
        self.assertEqual([row['issued_shares'] for row in result['operating_history']],[1348243150,1342943150,1342943150])
        self.assertEqual(result['coverage']['issued_share_rows'],3)
        self.assertEqual([row['shares_source'].split('#page=')[-1] for row in result['operating_history']],['47','52','52'])
        self.assertEqual(result['coverage']['strategy_eligible_years'],0)
        self.assertEqual(result['operating_history'][0]['revenue'],6301002000)

    def test_missing_fx_does_not_disable_hkd_model(self):
        with patch.object(h,'verified_document',return_value=True),patch.object(fx,'fetch',return_value={}):
            r=h.reconstruct('00700',as_of=dt.date(2026,10,26))
        self.assertEqual(r['coverage']['per_share_values'],4)
        self.assertEqual(r['coverage']['historical_fx_rows'],0)
        self.assertTrue(all(row['gaps'] for row in r['operating_history']))

    def test_asof_excludes_unpublished_year_and_honors_year_window(self):
        with patch.object(h,'verified_document',return_value=True),patch.object(fx,'fetch',return_value=archive()):
            r=h.reconstruct('00700',years=1,as_of=dt.date(2026,4,8))
        self.assertFalse(r['operating_history']);self.assertEqual(r['skipped_years'][0]['year'],2025)
        r=self.reconstruct(years=1);self.assertEqual([x['year'] for x in r['operating_history']],[2025])
        for invalid in (True,0,21,1.2):
            with self.assertRaises(ValueError):h.reconstruct('00700',invalid)

    def test_unsupported_dcf_never_substituted_and_us_route_unchanged(self):
        with patch('hk_historical_dcf.reconstruct',return_value={'dcf':True}) as call:
            self.assertEqual(backtest.run_backtest('00700','HK',model='DCF'),{'dcf':True})
            call.assert_called_once_with('00700',years=8)
        with patch('hk_historical_dcf.reconstruct',return_value={'dcf':True}) as call:
            self.assertEqual(backtest.run_backtest('09992','HK',model='DCF'),{'dcf':True})
            call.assert_called_once_with('09992',years=8)
        with patch('us_historical.reconstruct',return_value={'sentinel':True}) as call:
            self.assertEqual(backtest.run_backtest('aapl','US'),{'sentinel':True});call.assert_called_once_with('AAPL',years=8)
        with patch.object(h,'reconstruct',return_value={'hk':True}) as call:
            self.assertEqual(backtest.run_backtest('00700','HK'),{'hk':True});call.assert_called_once_with('00700',years=8)

    def test_generic_hk_has_no_current_shares_or_cashflow_dependency(self):
        hist=[{'year':'2024','net_income':100,'fcf':99}]
        with patch.object(backtest,'fetch_hk_financial_history',return_value={'history':hist}),\
             patch.object(backtest,'_hk_monthly',return_value=[('2025-01-01',1)]*24),\
             patch.object(backtest,'get_stock_data',side_effect=AssertionError('latest data')),\
             patch.object(backtest,'_backtest_core',return_value={}) as core:
            backtest._backtest_hk('00939',8,12,.15,100)
        self.assertIsNone(core.call_args.kwargs['shares']);self.assertIsNone(core.call_args.kwargs['payout']);self.assertIsNone(core.call_args.kwargs['fcf_conv'])

    def test_corrupt_original_files_and_missing_publication_proof_fail_closed(self):
        with patch.object(h,'verified_document',return_value=False):
            r=h.reconstruct('00700',as_of=dt.date(2026,10,26))
        self.assertFalse(r['operating_history']);self.assertEqual(len(r['skipped_years']),8)
        with patch.object(h,'verified_document',side_effect=lambda url,digest:digest not in [x.get('publication_hash') for x in TENCENT]),patch.object(fx,'fetch',return_value=archive()):
            r=h.reconstruct('00700',as_of=dt.date(2026,10,26))
        self.assertEqual([x['year'] for x in r['operating_history']],[2024,2025])

    def test_verified_file_recovers_fresh_install_and_rejects_changed_document(self):
        raw=b'%PDF-test';digest=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as tmp,patch.object(h,'CACHE',Path(tmp)):
            with patch('web_research.retrieve',return_value=('source','application/pdf',raw)) as fetch:
                self.assertTrue(h.verified_document('https://example.com/a.pdf',digest))
                self.assertTrue(h.verified_document('https://example.com/a.pdf',digest));self.assertEqual(fetch.call_count,1)
            (Path(tmp)/(digest+'.pdf')).write_bytes(b'%PDF-changed')
            self.assertFalse(h.verified_document('https://example.com/a.pdf',digest))
        with tempfile.TemporaryDirectory() as tmp,patch.object(h,'CACHE',Path(tmp)),patch('web_research.retrieve',return_value=('source','application/pdf',b'<html>blocked</html>')):
            self.assertFalse(h.verified_document('https://example.com/a.pdf',digest))

if __name__=='__main__':unittest.main()
