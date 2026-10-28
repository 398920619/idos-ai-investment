"""Treasury shares, cash overlap and unresolved equity claims must fail safely."""
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]

import tencent_historical_capital as capital
import hk_historical_dcf as history
from hk_historical_sources import TENCENT


class TencentCapitalTests(unittest.TestCase):
    def test_annual_eps_is_scaled_period_evidence_not_year_end_denominator(self):
        for year,basic,adjust,diluted,profit,deduction in [
                (2024,9269,139,9408,194073,1343),(2025,9085,159,9244,224842,1572)]:
            a=capital.audit(self.document(year));f={r['key']:r for r in a['rows']}
            self.assertEqual(a['annual_eps_status'],'reconciled_period_measure')
            for key,value in [('eps_basic_weighted',basic),('eps_dilution_adjustment',adjust),('eps_diluted_weighted',diluted)]:
                self.assertEqual(f[key]['value'],value*1_000_000)
                self.assertEqual(f[key]['unit'],'股')
            self.assertEqual(f['eps_adjusted_profit']['value'],(profit-deduction)*1e6)
            self.assertNotEqual(a['basic_period_end_shares'],f['eps_basic_weighted']['value'])
            self.assertIsNone(a['valuation_shares']);self.assertIsNone(a['common_equity_value'])

    def test_book_tax_reconciles_without_creating_sale_tax_or_net_debt(self):
        for year,gross,offset,net,retained in [(2024,25178,6632,18546,131379),(2025,29971,8287,21684,202789)]:
            a=capital.audit(self.document(year));f={r['key']:r for r in a['rows']}
            self.assertEqual(a['tax_status'],'reconciled_book_tax')
            for key,value in [('dtl_gross',gross),('dtl_offset',offset),('dtl_net',net),('retained_earnings_without_withholding',retained)]:
                self.assertEqual(f[key]['value'],value*1e6)
            self.assertIsNone(a['valuation_net_debt']);self.assertFalse(a['ready_for_per_share'])
        facts=deepcopy(capital.FACTS);facts[2025]['retained_earnings_without_withholding']['value']+=99999
        with patch.object(capital,'FACTS',facts):a=capital.audit(self.document(2025))
        self.assertEqual(a['cash_net_book_subtotal'],265358e6)
        self.assertIsNone(a['common_equity_value'])

    def test_bad_eps_or_tax_facts_preserve_independent_share_checks(self):
        for key,mutation,status in [('eps_dilution_adjustment','missing','annual_eps_status'),
                ('eps_diluted_weighted','unit','annual_eps_status'),('eps_subsidiary_deduction','conflict','annual_eps_status'),
                ('dtl_investment_fv','missing','tax_status'),('dtl_offset','conflict','tax_status'),('dtl_net','unit','tax_status')]:
            with self.subTest(key=key,mutation=mutation):
                facts=deepcopy(capital.FACTS)
                if mutation=='missing':facts[2025].pop(key)
                elif mutation=='unit':facts[2025][key]['unit']='shares'
                else:facts[2025][key]['value']+=1
                with patch.object(capital,'FACTS',facts):a=capital.audit(self.document(2025))
                self.assertEqual(a[status],'unavailable')
                self.assertEqual(a['share_status'],'reconciled_basic')
                self.assertEqual(a['basic_period_end_shares'],9032821385)
                self.assertFalse(a['ready_for_per_share']);self.assertIsNone(a['valuation_shares'])

    def test_publication_snapshot_gap_is_not_a_year_end_share_gap(self):
        for snapshot in ({'status':'unavailable','reason':'公告不可用'},
                         {'status':'snapshot_reconciled','remaining':'披露日前奖励持股缺失'}):
            with patch.object(history,'verified_document',return_value=True),\
                 patch('tencent_historical_share_events.audit',return_value=snapshot),\
                 patch.object(history.historical_fx,'conversion',return_value={'status':'unavailable','reason':'test'}):
                result=history.reconstruct('00700',as_of='2026-10-27')
            for r in result['operating_history']:
                a=r['capital_audit']
                self.assertEqual(a['valuation_basis_date'],r['report_date'])
                self.assertEqual(a['knowledge_cutoff'],r['published_at'])
                self.assertFalse(a['needs_publication_date_shares'])
                self.assertEqual(a['share_status'],'reconciled_basic')
                self.assertNotIn(snapshot.get('reason',snapshot.get('remaining')),r['missing'])
                self.assertEqual(a['prepublication'],snapshot)
                self.assertIsNone(r['shares'])

    def document(self,year):
        return next(deepcopy(d) for d in TENCENT if d['year']==year)

    def test_three_independent_share_rollforwards_use_original_year_units(self):
        for year,issued,treasury,awards,basic in [
            (2024,9224914953,9250000,82739793,9132925160),
            (2025,9120235999,6322000,81092614,9032821385)]:
            a=capital.audit(self.document(year));fields={f['key']:f for f in a['rows']}
            self.assertTrue(all(c['status']=='matched' for c in a['checks']))
            self.assertEqual(a['share_status'],'reconciled_basic')
            self.assertEqual(a['basic_period_end_shares'],basic)
            self.assertEqual(a['issued_ex_treasury'],issued-treasury)
            for key,value in [('issued',issued),('treasury',treasury),('award_held',awards)]:
                self.assertEqual(fields[key]['value'],value);self.assertEqual(fields[key]['unit'],'股')
            # Already cancelled shares are reflected in issued capital, not deducted twice.
            self.assertEqual(basic,issued-treasury-awards)
            self.assertIsNone(a['diluted_shares']);self.assertIsNone(a['valuation_shares'])

    def test_lease_included_restricted_cash_not_deducted_twice(self):
        for year,debt,net,term in [(2024,358112,225593,270578),(2025,406399,265358,307103)]:
            a=capital.audit(self.document(year))
            self.assertEqual(a['debt_book_subtotal'],debt*1e6)
            self.assertEqual(a['cash_net_book_subtotal'],net*1e6)
            self.assertEqual(a['term_deposits_book'],term*1e6)
            self.assertIsNone(a['valuation_net_debt'])
        ledger=deepcopy(capital.FACTS);ledger[2025]['restricted_cash']['value']+=100
        with patch.object(capital,'FACTS',ledger):
            self.assertEqual(capital.audit(self.document(2025))['cash_net_book_subtotal'],265358e6)

    def test_market_notes_value_and_minorities_never_automatically_added(self):
        a=capital.audit(self.document(2024));fields={f['key']:f for f in a['rows']}
        self.assertEqual(fields['notes_fair_value']['value'],119824e6)
        self.assertEqual(fields['nci_book']['value'],80348e6)
        self.assertEqual(fields['redemption']['value'],8725e6)
        self.assertFalse(a['ready_for_per_share']);self.assertIsNone(a['common_equity_value'])
        self.assertIn('重叠','；'.join(a['blockers']))

    def test_missing_or_inconsistent_treasury_never_defaults_to_zero(self):
        for missing in (True,False):
            ledger=deepcopy(capital.FACTS)
            if missing:ledger[2025].pop('treasury')
            else:ledger[2025]['treasury']['value']+=1
            with patch.object(capital,'FACTS',ledger):a=capital.audit(self.document(2025))
            self.assertEqual(a['share_status'],'unavailable');self.assertIsNone(a['basic_period_end_shares'])
            self.assertFalse(a['ready_for_per_share'])

    def test_stock_count_crosscheck_and_bad_units_fail_closed(self):
        d=self.document(2025);d['issued_shares']+=1
        self.assertEqual(capital.audit(d)['share_status'],'unavailable')
        for invalid in (True,float('nan'),-1,81.5):
            ledger=deepcopy(capital.FACTS);ledger[2025]['award_held']['value']=invalid
            with patch.object(capital,'FACTS',ledger):a=capital.audit(self.document(2025))
            self.assertEqual(a['share_status'],'unavailable')
            self.assertIsNone(a['basic_period_end_shares'])

    def test_missing_debt_component_is_missing_not_zero(self):
        ledger=deepcopy(capital.FACTS);ledger[2025].pop('lease_current')
        with patch.object(capital,'FACTS',ledger):a=capital.audit(self.document(2025))
        self.assertIsNone(a['debt_book_subtotal']);self.assertIsNone(a['cash_net_book_subtotal'])
        self.assertEqual(a['share_status'],'reconciled_basic')

    def test_liability_reconciliation_conflict_is_reported(self):
        ledger=deepcopy(capital.FACTS);ledger[2025]['redemption']['value']+=1
        with patch.object(capital,'FACTS',ledger):a=capital.audit(self.document(2025))
        self.assertTrue(a['errors']);self.assertTrue(any(c['status']=='conflict' for c in a['checks']))
        self.assertIsNone(a['common_equity_value'])

    def test_original_pdf_period_and_facts_are_immutable(self):
        before=deepcopy(capital.FACTS)
        a=capital.audit(self.document(2024));a['rows'][0]['value']=0
        self.assertEqual(capital.FACTS,before)
        for key,value in [('hash',self.document(2025)['hash']),('report_date','2025-12-31')]:
            d=self.document(2024);d[key]=value
            self.assertEqual(capital.audit(d)['status'],'unavailable')
        a=capital.audit(self.document(2024))
        for f in a['rows']:
            self.assertEqual(f['content_hash'],self.document(2024)['hash'])
            self.assertEqual(f['period'],'2024-12-31')
            self.assertTrue(f['source'].endswith('#page='+str(f['page'])))

    def test_history_keeps_enterprise_but_blocks_per_share_after_share_audit(self):
        with patch.object(history,'verified_document',return_value=True),\
             patch.object(history.historical_fx,'conversion',return_value={'status':'unavailable','reason':'test'}),\
             patch('backtest.get_stock_data',side_effect=AssertionError('No latest snapshot')):
            r=history.reconstruct('00700',as_of='2026-10-27')
        self.assertEqual(r['coverage']['reconciled_share_rows'],2)
        self.assertEqual(r['coverage']['enterprise_values'],2)
        self.assertEqual(r['coverage']['per_share_values'],0)
        for row in r['operating_history']:
            self.assertGreater(row['capital_audit']['basic_period_end_shares'],0)
            self.assertIsNone(row['shares']);self.assertIsNone(row['net_debt'])
            self.assertTrue(all(v is None for v in row['dcf_scenarios'].values()))
            self.assertNotIn('已发行股数仅为原始资料','；'.join(row['missing']))

    def test_original_option_and_award_ledgers_are_distinct_from_issued_shares(self):
        for year,options,awards,vested,net in [(2024,109221125,125329046,4174,13355702),
                                             (2025,77706770,118038714,4336,17751184)]:
            a=capital.audit(self.document(year));f={r['key']:r for r in a['rows']}
            self.assertEqual(a['dilution_status'],'movements_reconciled')
            self.assertEqual(f['options_outstanding']['value'],options)
            self.assertEqual(f['awards_outstanding']['value'],awards)
            self.assertEqual(f['awards_vested_pending']['value'],vested)
            self.assertEqual(f['options_exercised']['value']-f['options_surrendered_shares']['value'],net)
            self.assertNotEqual(f['awards_outstanding']['value'],f['award_held']['value'])
            self.assertEqual(f['options_outstanding']['unit'],'份')
            self.assertEqual(f['options_average_strike']['unit'],'HKD／股')
            self.assertIsNone(a['valuation_shares']);self.assertIsNone(a['diluted_shares'])

    def test_options_and_awards_missing_conflicting_or_impossible_stop_dilution(self):
        cases=[('options_surrendered_shares',None),('option_band_2',0),
               ('awards_transferred',1),('options_exercisable',999999999),
               ('awards_vested_pending',999999999),('options_average_strike',None)]
        for key,value in cases:
            with self.subTest(key=key):
                facts=deepcopy(capital.FACTS)
                if value is None:facts[2024].pop(key)
                else:facts[2024][key]['value']=value
                with patch.object(capital,'FACTS',facts):a=capital.audit(self.document(2024))
                self.assertEqual(a['dilution_status'],'unavailable')
                self.assertEqual(a['share_status'],'reconciled_basic')
                self.assertIsNone(a['diluted_shares']);self.assertFalse(a['ready_for_per_share'])
                self.assertIn('不能视为零稀释','；'.join(a['blockers']))

    def test_classified_investments_reconcile_without_creating_equity_adjustments(self):
        for year,fv,pl,oci in [(2024,280088,8655,285134),(2025,349313,7519,323116)]:
            a=capital.audit(self.document(year));f={r['key']:r for r in a['rows']}
            self.assertEqual(a['investment_status'],'categories_reconciled')
            for key,value in [('listed_associates_fv',fv),('fvtpl_listed',pl),('fvoci_listed',oci)]:
                self.assertEqual(f[key]['value'],value*1e6)
                self.assertEqual(f[key]['content_hash'],self.document(year)['hash'])
            self.assertIsNone(a['common_equity_value']);self.assertIsNone(a['valuation_net_debt'])
            self.assertIn('重复加回','；'.join(a['blockers']))

    def test_investment_detail_conflict_or_missing_does_not_erase_share_audit(self):
        for key,value in [('fvtpl_unlisted',1),('listed_associates_fv',None),('fvoci_treasury',None)]:
            facts=deepcopy(capital.FACTS)
            if value is None:facts[2025].pop(key)
            else:facts[2025][key]['value']=value
            with patch.object(capital,'FACTS',facts):a=capital.audit(self.document(2025))
            self.assertEqual(a['investment_status'],'unavailable')
            self.assertEqual(a['share_status'],'reconciled_basic')
            self.assertEqual(a['dilution_status'],'movements_reconciled')
            self.assertIsNone(a['common_equity_value'])

    def test_wrong_but_recognized_units_are_not_silently_scaled(self):
        for key,unit in [('options_outstanding','shares'),('options_average_strike','CNY_million'),
                         ('listed_associates_fv','HKD_per_share'),('issued','CNY_million')]:
            facts=deepcopy(capital.FACTS);facts[2024][key]['unit']=unit
            with patch.object(capital,'FACTS',facts):a=capital.audit(self.document(2024))
            self.assertNotIn(key,[f['key'] for f in a['rows']])
            self.assertIn('原始字段无效：'+key,a['errors'])

    def test_current_year_column_is_used_even_when_comparative_band_label_changes(self):
        a=capital.audit(self.document(2024));b=capital.audit(self.document(2025))
        f={r['key']:r for r in a['rows']};g={r['key']:r for r in b['rows']}
        self.assertEqual(f['option_band_1']['strike_low'],355.51)
        self.assertEqual(g['option_band_1']['strike_low'],357.86)
        self.assertEqual(f['option_band_1']['page'],244)
        self.assertEqual(g['option_band_1']['page'],252)
        self.assertEqual(f['options_average_strike']['value'],349.18)
        self.assertEqual(g['options_average_strike']['value'],367.56)

    def test_prepublication_vintage_cannot_leak_new_capital_facts(self):
        with patch.object(history,'verified_document',return_value=True),\
             patch.object(history.historical_fx,'conversion',return_value={'status':'unavailable','reason':'test'}):
            r=history.reconstruct('00700',as_of='2026-04-08')
        self.assertTrue(r['operating_history'])
        self.assertNotIn(2025,[row['year'] for row in r['operating_history']])
        for row in r['operating_history']:
            self.assertTrue(all(f['period']==row['report_date'] for f in row['capital_audit']['rows']))
