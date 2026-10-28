"""Frozen-input editor regressions. No network, model calls or real database writes."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
from fastapi.testclient import TestClient
import ai_client
import local_store
import main
import research_pack
from sample_data import get_sample


class ValuationEditorApiTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        db=patch.object(local_store,'DB',Path(tmp.name)/'isolated.sqlite3');db.start();self.addCleanup(db.stop)
        self.client=TestClient(main.app);self.addCleanup(self.client.close)
        self.stock=dict(get_sample('600519'),report_date='2025-12-31',financial_currency='CNY',valuation_currency='CNY')
        self.pack=research_pack.build(self.stock)

    def recompute(self,**extra):
        return self.client.post('/api/stock/recompute',json={'code':'600519','research_pack_id':self.pack['id'],
            'assumptions':{},'simulation':{'runs':11,'seed':17,'dispersion':0},**extra})

    def test_compact_reporting_date_supplement_keeps_frozen_source_and_rejects_other_year(self):
        self.pack=research_pack.build({**self.stock,'report_date':'20251231','normalized_tax_rate':None})
        update={'field':'normalized_tax_rate','value':.25,'source':'测试年报税率附注',
                'period':'2025-12-31','user_supplied':True}
        wrong=self.recompute(field_updates=[{**update,'period':'2024-12-31'}])
        self.assertEqual(wrong.status_code,400,wrong.text)
        response=self.recompute(field_updates=[update])
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['data']['report_date'],'2025-12-31')
        self.assertEqual(response.json()['data']['normalized_tax_rate'],.25)
        self.assertEqual(research_pack.get(self.pack['id'])['stock']['report_date'],'20251231')
        self.assertIsNone(research_pack.get(self.pack['id'])['stock']['normalized_tax_rate'])

    def test_recompute_same_snapshot_applies_assumptions_and_all_local_views(self):
        with patch.object(main.data_provider,'get_stock_data') as network,patch.object(ai_client,'chat') as chat:
            response=self.recompute(assumptions={'growth':.07,'wacc':.12},model='DCF')
        self.assertEqual(response.status_code,200,response.text)
        data=response.json();self.assertEqual(data['research_pack_id'],self.pack['id'])
        self.assertEqual(data['valuation']['assumptions']['growth'],.07)
        self.assertEqual(data['valuation']['assumptions']['wacc'],.12)
        self.assertEqual(data['valuation']['simulation']['seed'],17)
        for key in ('industry_valuation','data_audit','dupont','mfi','decision_map','survival_timeline','industry','industry_quiz','learning'):
            self.assertIn(key,data)
        self.assertFalse(data['ai_called']);network.assert_not_called();chat.assert_not_called()
        self.assertEqual(research_pack.get(self.pack['id'])['stock'],self.stock)

    def test_reset_uses_data_defaults_and_drops_channel_override(self):
        response=self.recompute(assumptions={'wacc':.19},channel={'custom':'unused'},reset_defaults=True)
        self.assertEqual(response.status_code,200,response.text)
        data=response.json();self.assertEqual(data['valuation']['assumptions']['wacc'],data['default_assumptions']['wacc'])
        self.assertEqual(data['valuation']['channel'],{})

    def test_missing_us_cashflow_components_can_be_evidenced_without_overwriting_snapshot(self):
        from financial_derivation import derive
        stock={**self.stock,'cashflow_derivation_method':'us_cashflow_bridge','financial_currency':'USD',
            'valuation_currency':'USD','currency':'USD','ocf':1000,'capex':100,'stock_compensation':50,
            'pretax_profit':500,'income_tax_expense':100,'interest_expense':None,'finance_lease_additions':None,
            'fcff':None,'fcff_estimate':None}
        self.pack=research_pack.build(derive(stock))
        base={'source':'Test fixture annual note 8','period':'2025-12-31','currency':'USD','user_supplied':True}
        updates=[{**base,'field':'interest_expense','value':20},{**base,'field':'finance_lease_additions','value':10}]
        for changed in ({'value':-1},{'period':'2024-12-31'},{'currency':'CNY'},{'source':''}):
            response=self.recompute(field_updates=[{**updates[0],**changed}]);self.assertEqual(response.status_code,400)
        response=self.recompute(field_updates=updates)
        self.assertEqual(response.status_code,200,response.text);data=response.json()['data']
        self.assertEqual(data['fcff_estimate'],856)
        self.assertTrue(all(data['field_provenance'][k]['user_supplied'] for k in ('interest_expense','finance_lease_additions')))
        self.assertIsNone(research_pack.get(self.pack['id'])['stock']['fcff_estimate'])
        self.assertIsNone(research_pack.get(self.pack['id'])['stock']['interest_expense'])

    def test_supplement_creates_new_evidenced_snapshot_without_mutating_original(self):
        stock={**self.stock,'equity':None};self.pack=research_pack.build(stock)
        update={'field':'equity','value':123000,'source':'2025 年报，第 100 页','period':'2025-12-31','currency':'CNY','user_supplied':True}
        response=self.recompute(field_updates=[update])
        self.assertEqual(response.status_code,200,response.text);data=response.json()
        self.assertNotEqual(data['research_pack_id'],self.pack['id'])
        self.assertEqual(data['parent_research_pack_id'],self.pack['id'])
        self.assertEqual(data['data']['equity'],123000)
        self.assertIn('equity',data['data']['user_overrides'])
        self.assertEqual(data['data']['field_provenance']['equity']['source'],update['source'])
        self.assertEqual(data['data']['field_provenance']['equity']['value'],123000)
        self.assertIn('用户修改',next(e for e in data['research_pack']['evidence'] if e['metric']=='equity')['status'])
        self.assertIsNone(research_pack.get(self.pack['id'])['stock']['equity'])

    def test_supplement_rejects_overwrite_missing_source_mixed_period_or_currency(self):
        good={'field':'capex','value':100,'source':'2025 年报，第 100 页','period':'2025-12-31','currency':'CNY','user_supplied':True}
        for bad in ({**good,'field':'shares'},{**good,'source':''},{**good,'user_supplied':False},
                    {**good,'period':'2024-12-31'},{**good,'currency':'HKD'},{**good,'value':True}):
            with self.subTest(bad=bad):
                response=self.recompute(field_updates=[bad]);self.assertEqual(response.status_code,400,response.text)

    def test_unknown_currency_requires_explicit_evidence(self):
        self.pack=research_pack.build({**self.stock,'financial_currency':'UNKNOWN','valuation_currency':'UNKNOWN','capex':None})
        base={'source':'2025 年报，第 100 页','period':'2025-12-31','user_supplied':True}
        response=self.recompute(field_updates=[{**base,'field':'capex','value':100,'currency':'CNY'}])
        self.assertEqual(response.status_code,400,response.text)
        response=self.recompute(field_updates=[{**base,'field':'capex','value':100,'currency':'CNY'},
                                               {**base,'field':'financial_currency','value':'CNY'}])
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['data']['valuation_currency'],'CNY')
        self.assertTrue(response.json()['data']['field_provenance']['financial_currency']['user_supplied'])

    def test_supplemented_shares_refresh_per_share_metrics_and_nested_snapshot(self):
        self.pack=research_pack.build({**self.stock,'shares':None,'fcf':1000,'net_income':500,
            'fcf_per_share':None,'financials':{'shares':None,'fcf_per_share':None,'net_income':500}})
        response=self.recompute(field_updates=[{'field':'shares','value':100,'source':'年报股数附注，第 3 页',
                                               'period':'2025-12-31','user_supplied':True}])
        self.assertEqual(response.status_code,200,response.text);data=response.json()['data']
        self.assertEqual(data['fcf_per_share'],10);self.assertEqual(data['eps_current_shares'],5)
        self.assertEqual(data['financials']['shares'],100);self.assertEqual(data['financials']['fcf_per_share'],10)

    def test_rejects_other_company_pack_and_bad_simulation_without_fetching(self):
        for extra in ({'code':'601899'},{'simulation':{'runs':0}},{'assumptions':[]},{'field_updates':{}},
                      {'assumptions':{'wacc':True}},{'reset_defaults':'yes'}):
            with self.subTest(extra=extra),patch.object(main.data_provider,'get_stock_data') as fetch:
                response=self.recompute(**extra);self.assertEqual(response.status_code,400,response.text);fetch.assert_not_called()

    def test_quick_report_is_explicit_preview_and_matching_saved_report_is_saved(self):
        report={'version':'test-version','markdown':'fixture','reader_markdown':'fixture'}
        with patch('research_report.build',return_value=copy.deepcopy(report)),patch.object(main.ll,'build_learning_context',return_value={}):
            response=self.client.post('/api/stock/analyze',data={'code':'600519','research_pack_id':self.pack['id'],'mode':'quick','include_ai':'false'})
        self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['research_report_state'],'preview')
        saved={**report,'research_pack_id':self.pack['id'],'snapshot':{
            'assumptions':main.discovery_api.supplement(self.stock)['default_assumptions'],'channel':{}}}
        local_store.add_record('report',saved)
        with patch('research_report.build',return_value=copy.deepcopy(report)),patch.object(main.ll,'build_learning_context',return_value={}):
            response=self.client.post('/api/stock/analyze',data={'code':'600519','research_pack_id':self.pack['id'],'mode':'quick','include_ai':'false'})
        self.assertEqual(response.status_code,200,response.text);self.assertEqual(response.json()['research_report_state'],'saved')


if __name__=='__main__':unittest.main()
