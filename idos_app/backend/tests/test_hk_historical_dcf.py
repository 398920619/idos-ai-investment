"""Original-year accounting, unit and availability boundaries of HK DCF."""
import datetime as dt
import sys
from pathlib import Path
from copy import deepcopy
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
import hk_historical_dcf as h
import hk_dcf_facts as facts
from test_hk_historical import archive


class HistoricalDcfTests(unittest.TestCase):
    def reconstruct(self, code='00700', as_of=dt.date(2026,10,27), years=8, source=True, fx=True):
        data=archive(('2024-05-22','2025-04-07','2025-06-25','2026-04-08','2026-06-17')) if fx else {}
        with patch.object(h,'verified_document',return_value=source),\
             patch.object(h.historical_fx,'fetch',return_value=data),\
             patch('hk_fx.fetch',side_effect=AssertionError('no current FX')),\
             patch('backtest.get_stock_data',side_effect=AssertionError('no current financials')):
            return h.reconstruct(code,years=years,as_of=as_of)

    def test_tencent_original_cashflow_units_lease_and_working_signs(self):
        result=self.reconstruct();rows=result['operating_history']
        self.assertEqual([r['year'] for r in rows],[2024,2025])
        for row,ebit,tax,pretax,da,capex,rou,wc in [
            (rows[0],208099,45018,241485,56213,96048,4482,21881),
            (rows[1],241562,47448,277249,66028,112875,6839,16484)]:
            expected=(ebit*(1-tax/pretax)+da-capex-rou+wc)*1e6
            self.assertAlmostEqual(row['fcff']/1e6,expected/1e6)
            self.assertEqual(row['capex'],capex*1e6)
            calc=row['fcff_calculation'];self.assertFalse(calc['alignment_issues']);self.assertFalse(calc['metadata_gaps'])
            self.assertEqual(calc['inputs']['delta_nwc_cashflow'],-wc*1e6)
            self.assertGreater(row['enterprise_scenarios']['中性'],0)
            self.assertIsNone(row['net_debt']);self.assertIsNone(row['shares'])
            self.assertTrue(all(v is None for v in row['dcf_scenarios'].values()))
            self.assertLess(row['fx']['date'],row['published_at'])
            for field in row['field_provenance'].values():
                self.assertEqual(field['content_hash'],row['content_hash'])
                self.assertEqual(field['observation_period'],row['report_date'])
        self.assertEqual(rows[1]['inputs']['land_cash'],-6e6)
        self.assertEqual(result['coverage']['per_share_values'],0)
        self.assertEqual(result['coverage']['strategy_eligible_years'],0)
        self.assertNotIn('metrics',result)

    def test_enterprise_scenario_matches_independent_discount_arithmetic(self):
        row=self.reconstruct()['operating_history'][0];base=row['fcff']
        expected=sum(base*1.05**t/1.1**t for t in range(1,6))+base*1.05**5*1.02/.08/1.1**5
        self.assertAlmostEqual(row['original_enterprise_scenarios']['中性']/1e6,expected/1e6)
        self.assertAlmostEqual(row['enterprise_scenarios']['中性']/1e6,expected*row['fx']['rate']/1e6)

    def test_ali_separates_pure_depreciation_and_never_manufactures_fcff(self):
        rows=self.reconstruct('09988')['operating_history']
        self.assertEqual([r['report_date'] for r in rows],['2024-03-31','2025-03-31','2026-03-31'])
        self.assertEqual([r['inputs']['depreciation'] for r in rows],[23344e6,24515e6,34963e6])
        self.assertEqual([r['inputs']['mixed_depreciation'] for r in rows],[26640e6,29260e6,37067e6])
        self.assertEqual([r['capex'] for r in rows],[32929e6,85972e6,126937e6])
        self.assertEqual(rows[0]['field_provenance']['ppe_land_cash']['page'],262)
        for row in rows:
            self.assertIsNone(row['fcff']);self.assertEqual(row['status'],'inputs_incomplete')
            self.assertTrue(all(v is None for v in row['enterprise_scenarios'].values()))
            self.assertIn('经营现金流减资本支出不等同FCFF','；'.join(row['missing']))

    def test_source_failure_and_disclosure_gate_never_backfill(self):
        self.assertFalse(self.reconstruct(source=False)['operating_history'])
        self.assertFalse(self.reconstruct(as_of=dt.date(2025,4,7))['operating_history'])
        r=self.reconstruct(as_of=dt.date(2026,4,8),years=1)
        self.assertFalse(r['operating_history']);self.assertEqual(r['skipped_years'][0]['year'],2025)
        self.assertEqual(len(self.reconstruct(as_of=dt.date(2026,4,9),years=1)['operating_history']),1)
        self.assertEqual(len(self.reconstruct('09988',as_of=dt.date(2026,6,17))['operating_history']),2)
        self.assertEqual(len(self.reconstruct('09988',as_of=dt.date(2026,6,18))['operating_history']),3)

    def test_missing_fx_keeps_original_evidence_without_hkd_valuation(self):
        r=self.reconstruct(fx=False)
        self.assertEqual(r['coverage']['enterprise_values'],2);self.assertEqual(r['coverage']['hkd_enterprise_values'],0)
        for row in r['operating_history']:
            self.assertGreater(row['original_enterprise_scenarios']['中性'],0)
            self.assertTrue(all(v is None for v in row['enterprise_scenarios'].values()))

    def test_missing_component_cannot_default_to_zero(self):
        ledger=deepcopy(facts.TENCENT);ledger[2025].pop('right_of_use_additions')
        with patch.object(facts,'TENCENT',ledger):
            row=self.reconstruct(years=1)['operating_history'][0]
        self.assertIsNone(row['fcff']);self.assertEqual(row['status'],'inputs_incomplete')
        self.assertIn('right_of_use_additions','；'.join(row['missing']))

    def test_negative_start_never_forced_positive(self):
        ledger=deepcopy(facts.TENCENT);ledger[2025]['operating_ebit']['value']=-1e6
        with patch.object(facts,'TENCENT',ledger):
            row=self.reconstruct(years=1)['operating_history'][0]
        self.assertLess(row['fcff'],0)
        self.assertTrue(all(v is None for v in row['enterprise_scenarios'].values()))

    def test_original_ledger_not_mutated_and_range_validated(self):
        before=deepcopy(facts.TENCENT);self.reconstruct();self.assertEqual(facts.TENCENT,before)
        for years in (True,0,21,1.5):
            with self.assertRaises(ValueError):h.reconstruct('00700',years=years)
        with self.assertRaises(ValueError):h.reconstruct('09993')

    def test_popmart_native_thousands_lease_and_restricted_deposits(self):
        result=self.reconstruct('09992',fx=False)
        self.assertEqual(result['coverage']['enterprise_values'],3)
        self.assertEqual(result['coverage']['per_share_values'],0)
        self.assertEqual(result['coverage']['strategy_eligible_years'],0)
        expected=[
            (2023,1230646,326984,1415755,668565,392466,407785,138560),
            (2024,4154272,1057467,4365812,862823,516690,699560,245573),
            (2025,16890474,4024580,17036622,1117965,1171537,2419286,-3549872)]
        for r,(yr,ebit,tax,pbt,da,capex,lease,change) in zip(result['operating_history'],expected,strict=True):
            self.assertEqual(r['year'],yr)
            self.assertEqual(r['field_provenance']['operating_ebit']['original_unit'],'人民币千元')
            self.assertAlmostEqual(r['fcff']/1000,ebit*(1-tax/pbt)+da-capex-lease+change)
            self.assertEqual(r['fcff_calculation']['inputs']['delta_nwc_cashflow'],-change*1000)
            self.assertIsNone(r['enterprise_scenarios']['中性'])
            self.assertGreater(r['original_enterprise_scenarios']['中性'],0)
            self.assertIsNone(r['dcf_scenarios']['中性'])
            self.assertEqual('wc_restricted' in r['inputs'],yr==2025)

    def test_popmart_disclosure_cutoff_fingerprint_and_missing_fields(self):
        early=self.reconstruct('09992',as_of=dt.date(2026,4,20))
        self.assertEqual([r['year'] for r in early['operating_history']],[2023,2024])
        self.assertEqual(self.reconstruct('09992',source=False)['operating_history'],[])
        ledger=deepcopy(facts.POPMART);ledger[2025].pop('wc_restricted')
        with patch.object(facts,'POPMART',ledger):
            r=self.reconstruct('09992',years=1)['operating_history'][0]
        self.assertIsNone(r['fcff'])
        self.assertIn('wc_restricted',' '.join(r['missing']))
