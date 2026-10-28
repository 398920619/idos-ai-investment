"""Offline checks for event-loop responsiveness and unified WACC sensitivity."""
import asyncio
import copy
import datetime
import logging
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]

import httpx
from fastapi.testclient import TestClient
import enhancements
import local_store
import main
import research_pack
from unified_valuation import simulate


def stock(**changes):
    return {**{'code': 'FIXTURE', 'name': '测试公司', 'sector': '消费', 'currency': 'CNY',
               'financial_currency': 'CNY', 'valuation_currency': 'CNY', 'price': 30,
               'shares': 100, 'net_income': 50, 'revenue': 500, 'equity': 200,
               'fcff': 100, 'net_debt': 0, 'is_financial': False}, **changes}


class AsyncResponsivenessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # ASGITransport deliberately omits lifespan and production schedulers.
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url='http://testserver')
        self.addAsyncCleanup(self.client.aclose)

    async def assert_responsive(self, url, request, install, result):
        entered, release, finished = threading.Event(), threading.Event(), threading.Event()
        worker_threads = []
        loop_thread = threading.get_ident()

        def slow(*args, **kwargs):
            worker_threads.append(threading.get_ident())
            entered.set()
            release.wait(3)  # A regression must fail instead of hanging the suite.
            finished.set()
            return result

        with install(slow):
            task = asyncio.create_task(self.client.post(url, **request))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                self.assertFalse(finished.is_set(), 'blocking work completed before the event loop could respond')
                health = await asyncio.wait_for(self.client.get('/api/health'), timeout=1)
                self.assertEqual(health.status_code, 200)
                self.assertFalse(finished.is_set(), 'health waited for the slow request')
                self.assertEqual(health.json()['status'], 'ok')
                self.assertTrue(all(worker != loop_thread for worker in worker_threads))
            finally:
                release.set()
                response = await asyncio.wait_for(task, timeout=2)
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

    async def test_collection_does_not_block_health(self):
        result = {'code': 'FIXTURE', 'news': 2}
        response = await self.assert_responsive('/api/data/collect', {'json': {'code': 'FIXTURE'}},
            lambda fn: patch.dict(sys.modules, {'data_hub': SimpleNamespace(collect=fn)}), result)
        self.assertEqual(response, result)

    async def test_stock_fetch_for_shock_does_not_block_health(self):
        response = await self.assert_responsive('/api/stock/shock', {'data': {'code': 'FIXTURE', 'military': 2}},
            lambda fn: patch.object(main.data_provider, 'get_stock_data', side_effect=fn), {'price': 30})
        self.assertEqual({k:v for k,v in response.items() if k not in ('currency','base_price','as_of','research_pack_id')}, main.st.shock_matrix({'military': 2, 'climate': 0, 'economy': 0}, 30))

    async def test_macro_scenario_does_not_block_health(self):
        result = {'fixture': 'scenario'}
        response = await self.assert_responsive('/api/economy/scenario', {'json': {'gdp_delta': .5}},
            lambda fn: patch.dict(sys.modules, {'dynamic_economy': SimpleNamespace(run_scenario=fn)}), result)
        self.assertEqual(response, result)

    async def test_network_failure_status_contracts_are_preserved(self):
        def fail(*args, **kwargs):
            raise RuntimeError('offline fixture failure')

        with patch.dict(sys.modules, {'data_hub': SimpleNamespace(collect=fail)}), \
             patch.object(main.data_provider, 'get_stock_data', side_effect=fail), \
             patch.dict(sys.modules, {'dynamic_economy': SimpleNamespace(run_scenario=fail)}), \
             patch.object(main.logger, 'exception'):
            for url, request, status, detail in (
                ('/api/data/collect', {'json': {'code': 'FIXTURE'}}, 500, 'offline fixture failure'),
                ('/api/stock/shock', {'data': {'code': 'FIXTURE'}}, 400, 'offline fixture failure'),
                ('/api/economy/scenario', {'json': {}}, 500, '情景推演失败：offline fixture failure'),
            ):
                with self.subTest(url=url):
                    response = await self.client.post(url, **request)
                    self.assertEqual(response.status_code, status)
                    self.assertEqual(response.json()['detail'], detail)


class RecomputeFragilityTests(unittest.TestCase):
    def test_recompute_returns_mfi_for_its_current_frozen_valuation(self):
        data = stock(code='600519')
        with tempfile.TemporaryDirectory() as folder, patch.object(local_store, 'DB', Path(folder) / 'test.db'):
            pack = research_pack.build(data)
            client = TestClient(main.app)
            self.addCleanup(client.close)
            with patch.object(main.data_provider, 'get_stock_data') as fetch:
                response = client.post('/api/stock/recompute', json={
                    'code': '600519', 'research_pack_id': pack['id'],
                    'params': {'model': 'dcf', 'mc_runs': 23, 'wacc_mean': .12, 'base_growth_mean': .05}})
                fetch.assert_not_called()
            self.assertEqual(response.status_code, 200, response.text)
            payload = response.json()
            self.assertTrue(payload['mfi']['available'], payload['mfi'])
            self.assertEqual(payload['research_pack_id'], pack['id'])
            self.assertEqual(payload['mfi']['base_median_value'], payload['valuation']['scenarios']['neutral_p50'])
            self.assertEqual(payload['mfi']['source_snapshot_hash'], payload['valuation']['source_snapshot_hash'])
            self.assertEqual(payload['mfi'], enhancements.model_fragility(payload['data'], payload['valuation']))


class UnifiedFragilityTests(unittest.TestCase):
    def test_dcf_uses_current_distribution_and_simulation_settings(self):
        data = stock()
        value = simulate(data, {'wacc': .11}, runs=37, seed=91, dispersion=.25, model='DCF')
        original = copy.deepcopy((data, value))
        self.assertIsNone(value['dcf'], 'the test must use the new result shape')
        mfi = enhancements.model_fragility(data, value)
        self.assertTrue(mfi['available'], mfi)
        self.assertEqual(mfi['base_median_value'], value['scenarios']['neutral_p50'])
        self.assertEqual(mfi['simulation'], {'runs': 37, 'seed': 91, 'dispersion': .25})
        for delta, field in ((.01, 'wacc_plus_1pct_value'), (-.01, 'wacc_minus_1pct_value')):
            expected = simulate(data, {**value['assumptions'], 'wacc': .11 + delta},
                                value['channel'], runs=37, seed=91, dispersion=.25, model='DCF')
            self.assertEqual(mfi[field], expected['scenarios']['neutral_p50'])
        self.assertLess(mfi['wacc_plus_1pct_value'], mfi['base_median_value'])
        self.assertGreater(mfi['wacc_minus_1pct_value'], mfi['base_median_value'])
        self.assertEqual((data, value), original)

    def test_path_dcf_and_foreign_quote_keep_valuation_currency(self):
        data = stock(currency='HKD')
        path = {'fcff_path': [{'year': 1, 'fcff': -10, 'source': 'fixture'},
                              {'year': 2, 'fcff': 100, 'source': 'fixture'}],
                'future_shares': 100, 'funding_basis': 'fixture', 'wacc': .12}
        value = simulate(data, path, runs=17, seed=5, dispersion=.1)
        self.assertEqual(value['model'], '路径DCF')
        original = copy.deepcopy((data, value))
        mfi = enhancements.model_fragility(data, value)
        self.assertTrue(mfi['available'], mfi)
        self.assertEqual(mfi['model'], '路径DCF')
        self.assertEqual(mfi['currency'], 'CNY')
        self.assertEqual(mfi['base_median_value'], value['scenarios']['neutral_p50'])
        self.assertEqual((data, value), original)

    def test_effective_base_scenario_and_channel_are_replayed_once(self):
        data = stock(sector='白酒')
        channel = {'wholesale_price': 80, 'factory_price': 100, 'inventory_days': 30,
                   'contract_liability_yoy': 0, 'source': 'fixture', 'observed_at': str(datetime.date.today())}
        assumptions = {'wacc': .09, 'scenarios': {'base': {
            'stock': {'fcff': 120}, 'assumptions': {'growth': .04, 'wacc': .12}}}}
        value = simulate(data, assumptions, channel, runs=29, seed=7, dispersion=.2, model='DCF')
        original = copy.deepcopy((data, value))
        mfi = enhancements.model_fragility(data, value)
        self.assertTrue(mfi['available'], mfi)
        self.assertEqual(mfi['base_wacc'], .12)
        self.assertEqual(mfi['base_median_value'], value['scenarios']['neutral_p50'])
        effective = {key: val for key, val in value['assumptions'].items() if key != 'scenarios'}
        expected = simulate({**data, 'fcff': 120}, {**effective, 'wacc': .13}, channel,
                            runs=29, seed=7, dispersion=.2, model='DCF')
        self.assertEqual(mfi['wacc_plus_1pct_value'], expected['scenarios']['neutral_p50'])
        self.assertEqual((data, value), original)

    def test_wrong_snapshot_or_nonreproducible_baseline_is_unavailable(self):
        data = stock()
        value = simulate(data, runs=11, seed=3, dispersion=.1, model='DCF')
        wrong_stock = enhancements.model_fragility({**data, 'fcff': 200}, value)
        self.assertFalse(wrong_stock['available'])
        self.assertIn('快照', wrong_stock['reason'])
        modified = copy.deepcopy(value)
        modified['scenarios']['neutral_p50'] *= 2
        mismatch = enhancements.model_fragility(data, modified)
        self.assertFalse(mismatch['available'])
        self.assertIn('复现', mismatch['reason'])

    def test_missing_configuration_and_non_dcf_have_explicit_reasons(self):
        data = stock()
        value = simulate(data, runs=5, dispersion=0, model='DCF')
        cases = ({'model': 'PE'}, {'model': 'DDM'}, {'model': 'NONE'}, {'unified': False},
                 {'assumptions': {}}, {'channel': None}, {'simulation': {}}, {'scenarios': None})
        for changes in cases:
            with self.subTest(changes=changes):
                result = enhancements.model_fragility(data, {**value, **changes})
                self.assertFalse(result['available'])
                self.assertTrue(result['reason'])
                self.assertNotIn('sensitivity_pct', result)
                self.assertNotIn('verdict', result)

    def test_wacc_boundary_and_invalid_draws_are_unavailable(self):
        data = stock()
        # The baseline is valid, but reducing WACC by one point crosses g.
        value = simulate(data, {'wacc': .025, 'terminal_growth': .02}, runs=7, dispersion=0, model='DCF')
        self.assertIsNotNone(value['scenarios'])
        result = enhancements.model_fragility(data, value)
        self.assertFalse(result['available'])
        self.assertIn('WACC -1', result['reason'])
        self.assertNotIn('sensitivity_pct', result)
        # Baseline draws already cross the discount-rate boundary.
        invalid = simulate(data, {'wacc': .021, 'terminal_growth': .02}, runs=31, seed=3, dispersion=1, model='DCF')
        self.assertIsNone(invalid['scenarios'])
        self.assertFalse(enhancements.model_fragility(data, invalid)['available'])


if __name__ == '__main__':
    logging.getLogger('httpx').setLevel(logging.WARNING)
    unittest.main()
