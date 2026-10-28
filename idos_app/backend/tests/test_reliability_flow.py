"""Availability regressions: independent modules, currencies and provider history."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
from financial_quality import build_financial_quality
from valuation_currency import currency_context
from unified_valuation import simulate
from upgrade.engine import evaluate
from upgrade.data_bridge import DEFAULTS
from test_valuation_editor_api import ValuationEditorApiTests


class CurrencyAndSimulationTests(unittest.TestCase):
    def stock(self):
        return dict(code='01234',name='fixture',sector='消费',is_financial=False,price=100,
                    financial_currency='CNY',valuation_currency='CNY',currency='HKD',dps_currency='HKD',
                    dps=8,dividend_basis='年度港元股息',net_income=1000,revenue=10000,
                    equity=5000,fcff=1000,shares=100,net_debt=0)

    def test_ddm_original_currency_survives_scenarios_and_simulation(self):
        stock=self.stock();before=copy.deepcopy(stock)
        result=evaluate(stock,DEFAULTS)
        ddm=next(m for m in result['models'] if m['model']=='DDM')
        self.assertEqual(ddm['status'],'ok');self.assertEqual(ddm['currency'],'HKD')
        self.assertTrue(ddm['price_comparable']);self.assertFalse(result['price_comparable'])
        self.assertTrue(all(s['currency']=='HKD' for s in ddm['scenarios']))
        self.assertEqual(ddm['reverse_valuation']['status'],'solved')
        self.assertAlmostEqual(ddm['reverse_valuation']['forward_price'],100,places=3)
        output=simulate(stock,DEFAULTS,runs=10,dispersion=0,model='DDM')
        self.assertEqual(output['currency'],'HKD');self.assertTrue(output['price_comparable'])
        self.assertAlmostEqual(output['scenarios']['p50'],ddm['value'])
        self.assertTrue(currency_context(stock,output)['price_comparable'])
        self.assertEqual(stock,before)

    def test_unknown_dividend_currency_stays_blocked_without_blocking_pe(self):
        result=evaluate({**self.stock(),'dps_currency':'UNKNOWN'},DEFAULTS)
        self.assertNotEqual(next(m for m in result['models'] if m['model']=='DDM')['status'],'ok')
        self.assertEqual(next(m for m in result['models'] if m['model']=='PE')['status'],'ok')

    def test_ps_only_company_gets_a_distribution_without_inventing_cashflow(self):
        stock=dict(code='LOSS',name='fixture',sector='Technology',currency='USD',financial_currency='USD',
                   price=10,shares=100,revenue=1000,net_income=-10,is_financial=False)
        result=simulate(stock,DEFAULTS,runs=100)
        self.assertEqual(result['model'],'PS');self.assertEqual(result['simulation']['valid'],100)
        self.assertLess(result['scenarios']['p10'],result['scenarios']['p90'])
        self.assertNotIn('fcff',stock)

    def test_added_multiple_models_simulate_same_deterministic_baseline(self):
        stock={**self.stock(),'ebitda':1500}
        for model in ('PS','PB','PEG','EV/EBITDA'):
            with self.subTest(model=model):
                result=simulate(stock,DEFAULTS,runs=10,dispersion=0,model=model)
                self.assertEqual(result['simulation']['invalid'],0)
                self.assertEqual(result['scenarios']['p50'],result['deterministic_value'])
                self.assertIsNone(result['scenarios']['current_price'])


class FinancialHistoryTests(unittest.TestCase):
    def test_year_strings_and_individual_periods_are_kept(self):
        stock={'financial_currency':'CNY','financial_units':'元','report_date':'2025-12-31',
               'field_provenance':{'revenue':{'period':'2025-12-31','source':'current-only'}},
               'history':[{'year':'2024','revenue':100},{'year':2025,'revenue':120}]}
        before=copy.deepcopy(stock);result=build_financial_quality(stock)
        card=next(c for c in result['cards'] if c['id']=='revenue_growth')
        self.assertAlmostEqual(card['value'],20)
        self.assertEqual(card['inputs'][0]['period'],'2024')
        self.assertNotEqual(card['inputs'][0]['source'],'current-only')
        self.assertEqual(stock,before)

    def test_mixed_currency_or_nonconsecutive_year_never_produces_growth(self):
        for history in ([{'year':'2024','revenue':100,'financial_currency':'USD'}, {'year':'2025','revenue':120,'financial_currency':'CNY'}],
                        [{'year':'2023','revenue':100},{'year':'2025','revenue':120}],
                        [{'year':True,'revenue':100},{'year':'2025','revenue':120}]):
            result=build_financial_quality({'history':history})
            self.assertFalse(any(c['id']=='revenue_growth' for c in result['cards']))


class IdentityRecoveryTests(unittest.TestCase):
    def test_apple_mapping_failure_uses_sec_identity_record_not_a_blind_mapping(self):
        import us_disclosures as sec
        for tickers in (['AAPL'], ['OTHER']):
            with patch.object(sec,'download',side_effect=[RuntimeError('mapping unavailable'), {'tickers':tickers}]) as download:
                if tickers==['AAPL']:self.assertEqual(sec.company('AAPL'),320193)
                else:
                    with self.assertRaisesRegex(ValueError,'身份核验'):sec.company('AAPL')
                self.assertEqual(download.call_args.args[0],'https://data.sec.gov/submissions/CIK0000320193.json')

    def test_tencent_names_resolve_to_the_same_security(self):
        from upgrade.data_bridge import resolve
        for query in ['腾讯','腾讯股份','腾讯控股有限公司','腾讯控股','00700','0700.HK']:
            self.assertEqual(resolve(query),'00700')


class ModuleFailureTests(unittest.TestCase):
    setUp = ValuationEditorApiTests.setUp
    recompute = ValuationEditorApiTests.recompute
    def test_recompute_keeps_valuation_when_secondary_module_crashes(self):
        import main
        with patch.object(main.enh,'model_fragility',side_effect=RuntimeError('secret diagnostic')):
            response=self.recompute()
        self.assertEqual(response.status_code,200,response.text);result=response.json()
        self.assertTrue(result['valuation']['scenarios']);self.assertIn('industry',result)
        self.assertIn('mfi',result['module_errors']);self.assertNotIn('secret diagnostic',response.text)

    def test_learning_and_report_failure_do_not_destroy_other_modules(self):
        import main
        with patch.object(main.ll,'build_learning_context',side_effect=RuntimeError('failure')), \
             patch('research_report.build',side_effect=TimeoutError('private diagnostic')):
            response=self.client.post('/api/stock/analyze',data={'code':'600519','research_pack_id':self.pack['id'],
                                                               'mode':'quick','include_ai':'false'})
        self.assertEqual(response.status_code,200,response.text);result=response.json()
        self.assertTrue(result['valuation']['scenarios']);self.assertIn('industry',result);self.assertIn('industry_quiz',result)
        self.assertEqual(set(result['module_errors']),{'learning','research_report'})
        self.assertNotIn('private diagnostic',response.text)

# Keep unittest discovery from repeating the imported fixture suite.
del ValuationEditorApiTests

class MultipleStressTests(unittest.TestCase):
    def test_multiple_shock_replays_the_same_model_and_preserves_inputs(self):
        import stress
        stock=CurrencyAndSimulationTests().stock();before=copy.deepcopy(stock)
        for model in ('PE','PS','PB','PEG'):
            baseline=simulate(stock,DEFAULTS,runs=20,dispersion=0,model=model)
            result=stress.run_stress(stock,baseline,{'multiple_mult':.8})
            self.assertTrue(result['available']);self.assertEqual(result['stressed_model'],model)
            self.assertAlmostEqual(result['stressed_scenarios']['p50']/baseline['scenarios']['p50'],.8,places=4)
            self.assertEqual(stock,before)
        with self.assertRaises(ValueError):stress.run_stress(stock,baseline,{'fcf_mult':.8})

class AssetVersionTests(unittest.TestCase):
    def test_all_entry_pages_match_server_build_and_assets_revalidate(self):
        import main
        from fastapi.testclient import TestClient
        root=Path(__file__).resolve().parents[2]
        import re
        for path in [*(root/'static').glob('*.html'),*(root/'upgrade').glob('*.html')]:
            match=re.search(r'<meta name="idos-build" content="([^"]+)"',path.read_text())
            if match:self.assertEqual(match.group(1),main.APP_BUILD,str(path))
        client=TestClient(main.app);self.addCleanup(client.close)
        self.assertEqual(client.get('/static/integration.js').headers['cache-control'],'no-cache')
        self.assertEqual(client.get('/').headers['cache-control'],'no-store')

class SectorIdentityTests(unittest.TestCase):
    def test_platforms_are_not_classified_as_toys_or_pure_subscription_software(self):
        import data_provider as dp
        from industry import industry_card
        for code in ('00700','01024'):
            with patch.object(dp,'fetch_quote',return_value={'price':100,'currency':'HKD'}),patch.object(dp,'fetch_hk_fundamentals',return_value={'sector':'软件服务','revenue':1000,'financial_currency':'CNY'}):
                stock=dp.get_stock_data(code,force_mode='live')
            self.assertEqual(stock['sector'],'互联网/平台')
            self.assertEqual(stock['sector_original'],'软件服务')
            self.assertIn('接口分类',stock['sector_note'])
            self.assertEqual(industry_card(stock,{})['industry'],'互联网 / 平台')
