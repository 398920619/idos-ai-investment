"""Offline regressions for request boundaries, AI opt-out and frozen stress inputs."""
import ast
import copy
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
import ai_client
import local_store
import main
import prefailure
import research_pack
from sample_data import get_sample


class ApiControlTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db = patch.object(local_store, 'DB', Path(folder.name) / 'research.sqlite3')
        db.start()
        self.addCleanup(db.stop)
        # No lifespan: production schedulers must not start during API tests.
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)

    def test_every_api_route_rejects_foreign_origin_before_handler(self):
        fake_hub = SimpleNamespace(collect=Mock(), add_note=Mock(), add_metric=Mock())
        with patch.object(main.data_provider, 'get_stock_data') as fetch, \
             patch.object(ai_client, 'chat') as chat, \
             patch.object(ai_client, 'structured_chat') as structured, \
             patch.object(local_store, 'connection', side_effect=AssertionError('unexpected database access')), \
             patch.dict(sys.modules, {'data_hub': fake_hub}):
            checked = 0
            for route in main.app.routes:
                if not isinstance(route, APIRoute) or not route.path.startswith('/api/'):
                    continue
                url = re.sub(r'\{[^}]+\}', 'test', route.path)
                for method in route.methods - {'OPTIONS'}:
                    with self.subTest(method=method, url=url):
                        response = self.client.request(method, url, headers={'Origin': 'https://untrusted.example'})
                        self.assertEqual(response.status_code, 403, response.text)
                        checked += 1
            self.assertGreater(checked, 50)
            fetch.assert_not_called()
            chat.assert_not_called()
            structured.assert_not_called()
            for fn in vars(fake_hub).values():
                fn.assert_not_called()

    def test_rejects_simple_content_types_and_opaque_origins(self):
        cases = (
            ('/api/stock/analyze', 'application/x-www-form-urlencoded', 'code=600519'),
            ('/api/stock/analyze', 'multipart/form-data; boundary=test', '--test--'),
            ('/api/data/note', 'text/plain', '{"code":"600519","title":"forged"}'),
            ('/api/experts/council', 'application/json', '{"code":"600519"}'),
            ('/api/valuation', 'text/plain', '{"stock":{"code":"600519"}}'),
            ('/api/learning/feedback', 'application/x-www-form-urlencoded', 'code=600519'),
        )
        for origin in ('https://untrusted.example', 'null', '', 'http://localhost:8011.evil.example'):
            for url, content_type, body in cases:
                with self.subTest(origin=origin, url=url, content_type=content_type):
                    response = self.client.post(url, content=body, headers={'Origin': origin, 'Content-Type': content_type})
                    self.assertEqual(response.status_code, 403, response.text)

    def test_local_dynamic_port_and_cli_keep_write_access(self):
        save = Mock(return_value={'id': 'fixture'})
        fake_hub = SimpleNamespace(add_note=save)
        with patch.dict(os.environ, {'IDOS_PORT': '8019'}), patch.dict(sys.modules, {'data_hub': fake_hub}):
            origins = (None, 'http://127.0.0.1:8011', 'http://localhost:8011',
                       'http://127.0.0.1:8019', 'http://localhost:8019')
            for origin in origins:
                with self.subTest(origin=origin):
                    headers = {'Origin': origin} if origin else {}
                    response = self.client.post('/api/data/note', json={'code': '600519', 'title': 'fixture'}, headers=headers)
                    self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(save.call_count, len(origins))

    def test_local_preflight_is_handled_by_cors(self):
        response = self.client.options('/api/data/note', headers={
            'Origin': 'http://127.0.0.1:8011', 'Access-Control-Request-Method': 'POST',
            'Access-Control-Request-Headers': 'content-type'})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers['access-control-allow-origin'], 'http://127.0.0.1:8011')

    def test_cross_site_browser_get_without_origin_cannot_fetch_or_save_snapshot(self):
        with patch.object(main.discovery_api, 'load_stock') as fetch, patch.object(research_pack, 'build') as save:
            response = self.client.get('/api/stock?query=600519', headers={'Sec-Fetch-Site': 'cross-site'})
            self.assertEqual(response.status_code, 403, response.text)
            fetch.assert_not_called()
            save.assert_not_called()

    def test_ai_disabled_skips_all_preliminary_and_report_model_calls(self):
        pack = research_pack.build(get_sample('600519'))
        for mode, include_prefailure in (('full', True), ('full', False), ('quick', True)):
            with self.subTest(mode=mode, prefailure=include_prefailure), \
                 patch('company_research.collect', return_value={'documents': [], 'failures': [], 'note': 'offline fixture'}), \
                 patch('research_claims.draft') as draft, \
                 patch.object(prefailure, 'generate_prefailure') as debate, \
                 patch.object(ai_client, 'chat') as chat, \
                 patch.object(ai_client, 'structured_chat') as structured, \
                 patch.object(ai_client, 'OpenAI') as provider, \
                 patch.object(main.ll, 'build_learning_context', return_value={}):
                response = self.client.post('/api/stock/analyze', data={
                    'code': '600519', 'research_pack_id': pack['id'], 'mode': mode,
                    'include_ai': 'false', 'include_prefailure': str(include_prefailure).lower()})
                self.assertEqual(response.status_code, 200, response.text)
                payload = response.json()
                self.assertIn('research_report', payload)
                self.assertNotIn('prefailure', payload)
                for fn in (draft, debate, chat, structured, provider):
                    fn.assert_not_called()

    def test_enabled_ai_keeps_explicit_debate_switch(self):
        pack = research_pack.build(get_sample('600519'))
        for enabled in (True, False):
            with self.subTest(include_prefailure=enabled), \
                 patch('company_research.company_report', return_value={'markdown': 'fixture'}) as report, \
                 patch.object(prefailure, 'generate_prefailure', return_value={'source': 'fixture'}) as debate, \
                 patch.object(main.ll, 'build_learning_context', return_value={}):
                response = self.client.post('/api/stock/analyze', data={
                    'code': '600519', 'research_pack_id': pack['id'], 'include_ai': 'true',
                    'include_prefailure': str(enabled).lower()})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertTrue(report.call_args.args[0]['use_ai'])
                self.assertEqual(debate.call_count, int(enabled))

    def test_stress_rebuilds_frozen_baseline_with_exact_settings(self):
        stock = get_sample('600519')
        pack = research_pack.build(stock)
        settings = {'assumptions': {'peer_pe': 19}, 'channel': {'revenue': 100}}
        baseline = {'model': 'PE', 'simulation': {'runs': 31, 'seed': 17, 'dispersion': .2}}
        with patch.object(main.data_provider, 'get_stock_data') as fetch, \
             patch('unified_valuation.simulate', return_value=baseline) as simulate, \
             patch.object(main.st, 'run_stress', return_value={'base': baseline}) as stress:
            response = self.client.post('/api/stock/stress', data={
                'code': '600519', 'research_pack_id': pack['id'], 'industry_params': json.dumps(settings),
                'valuation_model': 'PE', 'mc_runs': '31', 'seed': '17', 'dispersion': '.2', 'growth': '2'})
            self.assertEqual(response.status_code, 200, response.text)
            fetch.assert_not_called()
            simulate.assert_called_once_with(stock, settings['assumptions'], settings['channel'],
                                             runs=31, seed=17, dispersion=.2, model='PE')
            stress.assert_called_once_with(stock, baseline, {'growth': 2.0})
            self.assertEqual(response.json()['research_pack_id'], pack['id'])

    def test_stress_rejects_other_company_snapshot_and_invalid_settings(self):
        pack = research_pack.build(get_sample('600519'))
        cases = ({'code': '601899'}, {'industry_params': '[]'}, {'industry_params': '{"channel": []}'},
                 {'industry_params': 'x' * 65537}, {'mc_runs': 0}, {'mc_runs': 10001},
                 {'dispersion': 'nan'}, {'dispersion': -1}, {'dispersion': 4})
        with patch.object(main.data_provider, 'get_stock_data') as fetch, \
             patch('unified_valuation.simulate') as simulate, patch.object(main.st, 'run_stress') as stress:
            for case in cases:
                with self.subTest(case=str(case)[:100]):
                    response = self.client.post('/api/stock/stress', data={
                        'code': '600519', 'research_pack_id': pack['id'], **case})
                    self.assertIn(response.status_code, (400, 422), response.text)
            fetch.assert_not_called()
            simulate.assert_not_called()
            stress.assert_not_called()


class PrefailureCorrectnessTests(unittest.TestCase):
    def test_module_parses_under_python311_grammar(self):
        # Grammar compatibility check on the current interpreter, not a 3.11 runtime test.
        source = Path(prefailure.__file__).read_text(encoding='utf-8')
        ast.parse(source, filename=prefailure.__file__, feature_version=(3, 11))

    def test_missing_distribution_has_no_exception_or_fabricated_probability(self):
        result = prefailure._local_debate(get_sample('600519'), {'model': 'NONE', 'scenarios': None})
        self.assertEqual(result['arbitrator']['consensus_distribution'], {'bullish_pct': None, 'bearish_pct': None})
        text = json.dumps(result, ensure_ascii=False)
        self.assertIn('缺少有效估值分布', text)
        self.assertNotIn('None%', text)
        self.assertNotIn('安全边际不足', text)

    def test_cross_currency_brief_and_local_templates_suspend_price_comparison(self):
        stock = {**get_sample('600519'), 'code': '00700', 'currency': 'HKD', 'financial_currency': 'CNY', 'price': 500}
        valuation = {'model': 'PE', 'currency': 'CNY', 'price_comparable': False, 'scenarios': {
            'neutral_p50': 600, 'optimistic_p90': 700, 'pessimistic_p10': 400, 'fat_tail_p5': 300,
            'current_price': 500, 'margin_of_safety_p50': 45, 'implied_upside_p50': 80, 'prob_value_above_price': 95}}
        original = copy.deepcopy(valuation)
        brief = prefailure.build_data_brief(stock, valuation)
        self.assertIn('现价:500 HKD', brief)
        self.assertIn('蒙特卡洛情景(单位CNY)', brief)
        self.assertIn('现价比较已暂停', brief)
        self.assertNotIn('中性安全边际=45', brief)
        report = prefailure._local_idos_report(stock, valuation)
        self.assertIn('现价比较暂停', report)
        self.assertNotIn('安全边际充足', report)
        debate = prefailure._local_debate(stock, valuation)
        self.assertIsNone(debate['arbitrator']['consensus_distribution']['bullish_pct'])
        self.assertIn('待核验', debate['consensus']['verdict'])
        self.assertNotIn('80%', json.dumps(debate, ensure_ascii=False))
        self.assertEqual(valuation, original)


if __name__ == '__main__':
    unittest.main()
