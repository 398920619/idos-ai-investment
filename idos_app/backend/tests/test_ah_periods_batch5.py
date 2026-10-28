import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
from overview_metrics import build, ratio_context, set_period_end_roe, derive_hk_payout
import data_provider as dp
import research_report
from upgrade.data_bridge import DEFAULTS


def matched(**changes):
    meta={'observation_period':'2025-12-31','start':'2025-01-01','currency':'CNY','share_basis':'ordinary_share'}
    return dict({'dps':2,'eps_reported':4,'dps_currency':'CNY','financial_currency':'CNY',
                 'field_provenance':{'dps':meta.copy(),'eps_reported':meta.copy()}},**changes)

class PeriodBatchFiveTests(unittest.TestCase):
    def test_unknown_roe_and_payout_do_not_acquire_annual_period(self):
        s={'roe':1,'payout_ratio':.2,'report_date':'2026-03-31','report_year':2026,'net_income':10,'equity':100}
        before=copy.deepcopy(s);r=build(s)
        self.assertIn('期间待核验',r['roe_label']);self.assertIn('期间待核验',r['payout_label'])
        self.assertEqual(r['roe_period_end'],10);self.assertEqual(s,before)
        self.assertNotEqual(r['roe_period'],'2026-03-31')

    def test_declared_ratio_period_kept_separate_from_report_period(self):
        s={'roe':1,'report_date':'2025-12-31','roe_period':'2026-06-30','payout_period':'TTM'}
        r=build(s);self.assertIn('2026-06-30',r['roe_label']);self.assertIn('TTM',r['payout_label'])

    def test_period_end_zero_profit_and_method_are_explicit(self):
        s={'net_income':0,'equity':100,'report_date':'2025-12-31'};set_period_end_roe(s)
        self.assertEqual(s['roe'],0);self.assertEqual(s['roe_method'],'period_end')
        self.assertEqual(build(s)['roe_label'],'净利 / 期末净资产')
        self.assertEqual(s['field_provenance']['roe']['observation_period'],'2025-12-31')

    def test_original_roe_not_replaced_by_period_end_ratio(self):
        s={'roe':1,'net_income':10,'equity':100};set_period_end_roe(s)
        self.assertEqual(s['roe'],1);self.assertNotIn('roe_method',s)

    def test_conflicting_financial_inputs_do_not_produce_comparison(self):
        for meta in ({'observation_period':'2024-12-31'},{'currency':'HKD'},{'unit':'百万元'}):
            s={'net_income':10,'equity':100,'field_provenance':{'net_income':{'observation_period':'2025-12-31','currency':'CNY','unit':'元'},'equity':meta}}
            set_period_end_roe(s);self.assertIsNone(s.get('roe'));self.assertNotIn('roe_period_end',build(s))

    def test_matching_payout_can_be_zero_and_is_labeled_arithmetic(self):
        for dps,expected in [(2,.5),(0,0)]:
            s=matched(dps=dps);derive_hk_payout(s)
            self.assertEqual(s['payout_ratio'],expected)
            self.assertEqual(s['payout_period'],'2025-01-01 至 2025-12-31')
            self.assertIn('不等同现金分红总额',s['field_provenance']['payout_ratio']['note'])

    def test_payout_requires_period_currency_share_basis_and_reported_eps(self):
        for key,value in [('observation_period','2026-03-31'),('observation_period','TTM'),('start','2025-07-01'),('start',None),('currency','HKD'),('share_basis','ADS'),('share_basis',None)]:
            s=matched();s['field_provenance']['dps'][key]=value;derive_hk_payout(s)
            self.assertIsNone(s.get('payout_ratio'))
        for changes in ({'eps_reported':None,'eps':4},{'eps_reported':0},{'eps_reported':-1},{'dps':-1}):
            s=matched(**changes);derive_hk_payout(s);self.assertIsNone(s.get('payout_ratio'))

    def test_matching_vague_or_invalid_dates_never_suffice(self):
        for date in ('TTM','2025 财年末期（建议）','2025-02-30'):
            s=matched()
            for meta in s['field_provenance'].values():meta['observation_period']=date
            derive_hk_payout(s);self.assertIsNone(s.get('payout_ratio'))

    def test_preserve_provider_payout_and_source(self):
        s=matched(payout_ratio=.2);before=copy.deepcopy(s);derive_hk_payout(s);self.assertEqual(s,before)

    def test_live_aggregation_does_not_mix_ttm_dividend_and_current_share_eps(self):
        f={'net_income':40,'equity':100,'shares':10,'financial_currency':'CNY','dps':2,'dps_currency':'CNY','dps_period':'TTM','report_date':'2025-12-31'}
        with patch.object(dp,'fetch_quote',return_value={'price':10,'currency':'HKD'}),patch.object(dp,'fetch_hk_fundamentals',return_value=f),patch('hk_fx.fetch',return_value={'status':'unavailable'}):
            s=dp.get_stock_data('01234',force_mode='live')
        self.assertEqual(s['eps_current_shares'],4);self.assertIsNone(s.get('payout_ratio'))
        self.assertIn('未匹配',s['payout_note']);self.assertEqual(s['roe_method'],'period_end')

    def test_pdf_small_negative_zero_roe_uses_explicit_percent_unit(self):
        import io
        from pdf_report import build_pdf, _pct
        from pypdf import PdfReader
        for value in (.998799,-.8,0,4.5):
            self.assertEqual(_pct(value,unit='percent'),f'{value:.2f}%')
        self.assertEqual(_pct(5),'500.00%')
        stock={'code':'09988','name':'阿里','roe':.998799,'payout_ratio':.234314,'shares':100,'currency':'HKD'}
        pdf=build_pdf({'data':stock})
        text='\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages)
        self.assertIn('1.00%',text);self.assertNotIn('99.88%',text)
        self.assertIn('期间待核验',text);self.assertIn('23.43%',text)

    def test_user_cleared_ratios_not_refilled(self):
        s=matched(net_income=10,equity=100,roe=None,payout_ratio=None,user_overrides=['roe','payout_ratio'])
        before=copy.deepcopy(s);set_period_end_roe(s);derive_hk_payout(s);self.assertEqual(s,before)

    def test_report_roe_evidence_does_not_claim_annual_date(self):
        s={'code':'01234','currency':'CNY','roe':1,'report_date':'2025-12-31','roe_period':'接口指标，期间未单列'}
        r=research_report.build({'stock':s,'assumptions':DEFAULTS})
        e=next(e for section in r['sections'] for e in section['evidence'] if e.get('variable')=='roe')
        self.assertNotEqual(e['as_of'],'2025-12-31');self.assertIn('期间待核验',e['claim'])

if __name__=='__main__':unittest.main()
