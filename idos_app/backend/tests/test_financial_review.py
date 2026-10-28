"""Financial presentation must preserve units, scope and frozen inputs."""
import copy
import sys
import unittest
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
from overview_metrics import build
from enhancements import dupont_and_cash, data_audit, decision_map, survival_timeline
from hk_fx import parse
from test_hk_fx import xml
from test_currency_stress_regressions import stock
from unified_valuation import simulate
from stress import run_stress


class FinancialReviewTests(unittest.TestCase):
    def dividend(self, **changes):
        s = dict(market='HK', currency='HKD', financial_currency='CNY', dps_currency='CNY',
                 dps=2, price=100, as_of='2026-10-26', valuation_fx=parse(xml(), '2026-10-26'))
        s.update(changes)
        return s

    def test_dividend_same_snapshot_fx_and_no_mutation(self):
        s=self.dividend();original=copy.deepcopy(s);r=build(s)
        self.assertEqual(r['dividend_yield'],2.4)
        self.assertIn('2026-10-23',r['dividend_note']);self.assertIn('ECB',r['dividend_note'])
        self.assertEqual(s,original)
        self.assertEqual(build(self.dividend(dps_currency='HKD',valuation_fx=None))['dividend_yield'],2)
        self.assertEqual(build(self.dividend(dps=0))['dividend_yield'],0)

    def test_missing_unknown_expired_fx_never_filled(self):
        for changes in ({'valuation_fx':None},{'dps_currency':'UNKNOWN'}, {'as_of':'2026-11-26'},
                        {'price':0},{'dps':float('nan')},{'dps':True}):
            with self.subTest(changes=changes):self.assertIsNone(build(self.dividend(**changes))['dividend_yield'])

    def test_official_annual_dividend_replaces_ttm_label(self):
        from hk_disclosures import supplement
        s=supplement('09992', {'report_date':'2025-12-31','dps':1,'dps_currency':'HKD','dps_period':'TTM'})
        self.assertEqual(s['dps_period'],'2025 财年末期（建议）')
        s.update(market='HK',currency='HKD',price=100,valuation_fx=parse(xml(),'2026-10-26'))
        self.assertIn('2025 财年末期',build(s)['dividend_note'])
        s['dps_period']='TTM';before=copy.deepcopy(s)
        self.assertIn('旧 TTM 标记与出处不一致',build(s)['dividend_note']);self.assertEqual(s,before)

    def test_roe_basis_never_guesses_annualization(self):
        r=build({'roe':10,'net_income':20,'equity':100,'report_year':2025})
        self.assertEqual(r['roe_period_end'],20)
        self.assertNotIn('年化约',r['roe_basis'])

    def test_dupont_zero_profit_and_small_negative_percent(self):
        for roe in (.8,0,-.8):
            r=dupont_and_cash(dict(roe=roe,net_income=0,revenue=100,total_assets=200,equity=100))
            self.assertTrue(r['available']);self.assertEqual(r['roe_rebuilt'],0)
            self.assertEqual(r['roe_reported'],roe)
        a=data_audit(dict(fcf=0,shares=100,net_income=0,equity=100,roe=0,eps=0))
        self.assertEqual(a['raw_fields']['fcf_per_share'],0)
        self.assertEqual([v['status'] for v in a['verification_log'][:2]],['info','info'])

    def test_cash_scope_and_period_guards(self):
        s=dict(net_income=50,revenue=500,total_assets=200,equity=100,ocf=80,net_income_consolidated=100)
        self.assertEqual(dupont_and_cash(s)['cash_conversion'],.8)
        for changes in ({'net_income_consolidated':None},{'net_income_consolidated':-1},{'is_financial':True},
                        {'field_provenance':{'ocf':{'period':'2025'},'net_income_consolidated':{'period':'2024'}}}):
            self.assertIsNone(dupont_and_cash({**s,**changes})['cash_conversion'])
        s['field_provenance']={'net_income':{'currency':'USD'},'equity':{'currency':'CNY'}}
        self.assertFalse(dupont_and_cash(s)['available'])

    def test_zero_growth_replays_engine_without_mutating_baseline(self):
        s=stock();v=simulate(s,runs=20,dispersion=0);old=copy.deepcopy((s,v))
        r=run_stress(s,v,{'growth':0,'terminal':0})
        expected=simulate(s,{**v['assumptions'],'growth':0,'terminal_growth':0},runs=20,dispersion=0,model='DCF')
        self.assertEqual(r['stressed_scenarios'],expected['scenarios']);self.assertNotEqual(r['stressed_scenarios'],r['baseline_scenarios'])
        self.assertEqual((s,v),old)

    def test_reference_bands_are_not_trade_orders(self):
        s=stock(total_assets=1000,total_liab=800,equity=100);v=simulate(s,runs=20,dispersion=0)
        v['scenarios']['pessimistic_p10']=0
        self.assertTrue(decision_map(v,s)['available'])
        text=' '.join(survival_timeline(s,v)['circuit_breakers'])
        for word in ('立即减仓','清仓避险','了结头寸'):self.assertNotIn(word,text)


class ShockSnapshotTests(unittest.TestCase):
    def test_shock_uses_frozen_quote_and_validates_range(self):
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        import main
        from research_pack import build as freeze
        from sample_data import get_sample
        s=get_sample('600519');s['price']=100;s['as_of']='2026-10-23'
        pack=freeze(s)
        with TestClient(main.app) as client, patch.object(main.data_provider,'get_stock_data') as fetch:
            args={'code':'600519','research_pack_id':pack['id'],'military':2}
            response=client.post('/api/stock/shock',data=args)
            self.assertEqual(response.status_code,200);r=response.json()
            self.assertTrue(r['educational_only']);self.assertEqual(r['base_price'],100);self.assertEqual(r['stressed_price'],98.4)
            self.assertEqual(r['as_of'],'2026-10-23');fetch.assert_not_called()
            self.assertEqual(client.post('/api/stock/shock',data={**args,'military':11}).status_code,422)
            self.assertEqual(client.post('/api/stock/shock',data={**args,'code':'00700'}).status_code,400)
