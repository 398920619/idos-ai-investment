import copy
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import business_research as br
import business_api
import local_store
from fastapi import FastAPI
from fastapi.testclient import TestClient


def inputs():
    p = br.default_input('09992')
    p['company'].update(name='样本公司', period='2026年度', currency='CNY', unit='订单', report_version='v1')
    for name in br.STAGES:
        p['stages'][name].update(period='2026年度', currency='CNY', unit='订单',
            volume=1000, unit_price=100, variable_cost_per_unit=60, fixed_cost=30000,
            cash_investment=100000, periods_per_year=1,
            maintenance_capex=1000, tax_cash=2000, working_capital_increase=2000)
    p['market'].update(period='2028年度', currency='CNY', boundary='中国某类产品成年消费者',
        customers=100000, frequency=2, net_spend=100, serviceable_ratio=.5,
        som_share=.1, target_year=2028, capacity_revenue=800000,
        competition_basis='条件假设：份额取决于竞品反应', capability_basis='条件假设：已有渠道计划待验证')
    return p


class BusinessResearchTests(unittest.TestCase):
    def test_three_phases_recalculate_without_mutating_input(self):
        p = inputs(); before = copy.deepcopy(p)
        p['stages']['mature']['unit_price'] = 90
        before = copy.deepcopy(p)
        model = br.build(p)
        self.assertEqual(p, before)
        self.assertEqual(model['ue']['current']['metrics']['unit_contribution'], 40)
        self.assertEqual(model['ue']['current']['metrics']['operating_profit'], 10000)
        self.assertEqual(model['ue']['current']['metrics']['breakeven_volume'], 750)
        self.assertEqual(model['ue']['current']['metrics']['period_cash_proxy'], 5000)
        self.assertEqual(model['ue']['current']['metrics']['cash_payback_years'], 20)
        self.assertEqual(model['ue']['mature']['metrics']['operating_profit'], 0)
        self.assertTrue(any('成熟状态不是乐观' in x for x in model['ue']['mature']['warnings']))
        self.assertTrue(model['calculations'][0]['inputs'][0]['provenance']['kind'] == 'assumption')

    def test_nonpositive_unit_contribution_never_reports_finite_break_even(self):
        p = inputs(); p['stages']['current']['variable_cost_per_unit'] = 110
        result = br.build(p)['ue']['current']
        self.assertIsNone(result['metrics']['breakeven_volume'])
        self.assertIsNone(result['metrics']['cash_payback_years'])
        self.assertTrue(any('增加销量' in w for w in result['warnings']))

    def test_stair_costs_change_break_even_and_expose_capacity_failure(self):
        p = inputs(); s = p['stages']['current']
        s.update(volume=1600, fixed_cost=50000, expansion_base_volume=1000,
                 step_volume=500, step_fixed_cost=10000, capacity_units=1400)
        metrics = br.build(p)['ue']['current']['metrics']
        self.assertEqual(metrics['expansion_steps'], 2)
        self.assertEqual(metrics['operating_profit'], -6000)
        self.assertEqual(metrics['breakeven_volume'], 1500)
        self.assertFalse(metrics['breakeven_within_capacity'])
        s['step_fixed_cost'] = 25000
        self.assertIsNone(br.build(p)['ue']['current']['metrics']['breakeven_volume'])

    def test_missing_step_parameters_do_not_silently_assume_free_expansion(self):
        p = inputs(); p['stages']['current']['step_fixed_cost'] = 10000
        model = br.build(p)
        self.assertNotIn('operating_profit', model['ue']['current']['metrics'])
        self.assertTrue(any('扩张台阶参数不完整' in i['message'] for i in model['issues']))
        p = inputs(); p['stages']['current'].update(step_volume=100, expansion_base_volume=1000)
        model = br.build(p)
        self.assertNotIn('operating_profit', model['ue']['current']['metrics'])
        self.assertIsNone(model['ue']['current']['metrics']['breakeven_volume'])

    def test_tax_capex_and_working_capital_unknown_are_not_zero(self):
        p = inputs(); p['stages']['current']['tax_cash'] = None
        m = br.build(p)['ue']['current']['metrics']
        self.assertIn('operating_profit', m)
        self.assertNotIn('cash_payback_years', m)
        self.assertNotIn('period_cash_proxy', m)

    def test_market_is_net_revenue_time_bound_and_supply_capped(self):
        m = br.build(inputs())['market']
        self.assertEqual(m['metrics']['TAM'], 20000000)
        self.assertEqual(m['metrics']['SAM'], 10000000)
        self.assertEqual(m['metrics']['demand_SOM'], 1000000)
        self.assertEqual(m['metrics']['SOM'], 800000)
        p = inputs(); p['market']['competition_basis'] = ''
        m = br.build(p)['market']
        self.assertIn('demand_SOM', m['metrics'])
        self.assertNotIn('SOM', m['metrics'])
        p['market']['revenue_basis'] = 'GMV'
        self.assertEqual(br.build(p)['market']['metrics'], {})
        p = inputs(); p['market']['target_year'] = None
        self.assertNotIn('demand_SOM', br.build(p)['market']['metrics'])

    def test_limits_nan_infinity_boolean_and_share_domain(self):
        for bad in (float('nan'), float('inf'), True, '100'):
            p = inputs(); p['stages']['current']['unit_price'] = bad
            with self.assertRaises(ValueError): br.build(p)
        p = inputs(); p['market']['som_share'] = 1.5
        with self.assertRaises(ValueError): br.build(p)
        p = inputs(); p['stages']['current']['periods_per_year'] = 0
        with self.assertRaises(ValueError): br.build(p)

    def test_source_chain_distinguishes_disclosure_from_assumption(self):
        p = inputs()
        p['sources']['stages.current.unit_price'] = {'kind': 'reported', 'source': 'https://example.com',
            'date': '2026-01-01', 'quote': '该产品每单净收入100元'}
        m = br.build(p)
        evidence = m['calculations'][0]['inputs'][0]['provenance']
        self.assertEqual(evidence['kind'], 'reported')
        self.assertIn('尚未独立核验', evidence['verification'])
        self.assertIn('https://example.com', br.render_markdown(m))
        del p['sources']['stages.current.unit_price']['quote']
        with self.assertRaises(ValueError): br.build(p)

    def test_default_does_not_invent_store_costs_or_quote_currency(self):
        report = {'company': {'code': '09992', 'name': '样本', 'currency': 'HKD', 'report_date': '2025FY'},
            'version': 'v1', 'snapshot': {'stock': {'revenue': 10000000}},
            'sections': [{'title': '商业模式', 'evidence': [{'claim': '品牌通过门店销售',
                'source': 'https://example.com', 'supporting_quote': '直营门店销售情况',
                'variable': '收入', 'falsifier': '门店恶化'}]}]}
        before = copy.deepcopy(report)
        default = br.default_input('09992', report)
        self.assertEqual(report, before)
        self.assertEqual(default['company']['currency'], '')
        self.assertIsNone(default['stages']['current']['volume'])
        self.assertTrue(default['canvas']['channels']['claim'].startswith('待复核线索'))
        self.assertEqual(br.build(default)['status'], 'partial')

    def test_banks_not_forced_into_order_economics(self):
        p = br.default_input('601939', {'company': {'code': '601939', 'name': '建设银行'}})
        m = br.build(p)
        self.assertEqual(m['ue']['status'], 'not_applicable')
        self.assertEqual(m['market']['status'], 'not_applicable')
        self.assertEqual(m['calculations'], [])

    def test_cohorts_remain_separate_and_version_read_does_not_recompute(self):
        p = inputs(); p['stages']['current']['cohorts'] = [{**p['stages']['current'], 'name': '新店首年', 'volume': 500}]
        m = br.build(p)
        self.assertEqual(m['ue']['current']['cohorts'][0]['metrics']['operating_profit'], -10000)
        self.assertEqual(m['ue']['current']['metrics']['operating_profit'], 10000)
        with tempfile.TemporaryDirectory() as temp, patch.object(local_store, 'DB', Path(temp) / 'db.sqlite'):
            rid = local_store.add_record('business_research', m)
            with patch('business_research.build') as rebuild:
                self.assertEqual(business_api.get_version(rid)['payload']['content_hash'], m['content_hash'])
                rebuild.assert_not_called()

    def test_complete_cohort_calculates_when_group_economics_are_missing(self):
        p = inputs(); cohort = copy.deepcopy(p['stages']['current'])
        p['stages']['current']['unit_price'] = None
        p['stages']['current']['variable_cost_per_unit'] = None
        p['stages']['current']['cohorts'] = [{**cohort, 'name': '首批门店'}]
        model = br.build(p)
        self.assertEqual(model['ue']['current']['metrics'], {})
        self.assertEqual(model['ue']['current']['cohorts'][0]['metrics']['operating_profit'], 10000)
        self.assertIn('首批门店', br.render_markdown(model))

    def test_empty_source_objects_do_not_disguise_unattributed_inputs(self):
        p = inputs()
        p['sources']['stages.current.unit_price'] = {'kind': 'assumption', 'source': '', 'date': '', 'note': ''}
        m = br.build(p)
        self.assertTrue(any(i['path'] == 'stages.current.unit_price' and i['severity'] == 'assumption' for i in m['issues']))
        self.assertIn('未提供依据', m['calculations'][0]['inputs'][0]['provenance']['verification'])

    def test_current_market_cannot_silently_become_future_som(self):
        p = inputs(); p['market']['period'] = '2026年度'
        m = br.build(p)['market']
        self.assertIn('SAM', m['metrics'])
        self.assertNotIn('SOM', m['metrics'])

    def test_market_and_unit_period_currency_required(self):
        p = inputs(); p['company']['unit'] = ''; p['stages']['current']['unit'] = ''
        self.assertEqual(br.build(p)['ue']['current']['metrics'], {})
        p = inputs(); p['market']['boundary'] = ''
        self.assertEqual(br.build(p)['market']['metrics'], {})


class BusinessAPITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = patch.object(local_store, 'DB', Path(self.temp.name) / 'business.db')
        self.db.start()
        app = FastAPI(); app.include_router(business_api.router)
        self.client = TestClient(app)

    def tearDown(self):
        self.db.stop(); self.temp.cleanup()

    def test_calculation_preview_and_save_are_company_report_bound(self):
        report = {'company': {'code': '09992'}, 'version': 'v1'}
        with patch('business_api._report', return_value=report):
            response = self.client.post('/api/business/calculate', json={'input': inputs(), 'save': False})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(local_store.records('business_research'), [])
            response = self.client.post('/api/business/calculate', json={'input': inputs(), 'save': True})
            self.assertEqual(response.status_code, 200)
            rid = response.json()['id']
            self.assertIn('markdown', response.json()['result'])
        self.assertEqual(len(local_store.records('business_research')), 1)
        with patch('business_research.build') as rebuild:
            self.assertEqual(self.client.get('/api/business/versions/' + rid).json()['payload']['company']['report_version'], 'v1')
            rebuild.assert_not_called()

    def test_binding_is_resolved_server_side_and_foreign_origin_cannot_save(self):
        response = self.client.post('/api/business/calculate', headers={'Origin': 'https://evil.example'},
                                    json={'input': inputs(), 'save': True})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(local_store.records('business_research'), [])
        with patch('business_api._report', side_effect=LookupError('绑定公司/版本不存在')):
            response = self.client.post('/api/business/calculate', json={'input': inputs(), 'save': True})
            self.assertEqual(response.status_code, 404)
        self.assertEqual(local_store.records('business_research'), [])

    def test_missing_report_binding_cannot_save_or_label_input_as_disclosed(self):
        p = inputs(); p['company']['report_version'] = ''
        with patch('business_api._report', return_value=None):
            self.assertEqual(self.client.post('/api/business/calculate', json={'input': p, 'save': True}).status_code, 400)
        p = inputs(); p['sources']['stages.current.unit_price'] = {'kind': 'reported', 'source': 'somewhere'}
        self.assertEqual(self.client.post('/api/business/calculate', json={'input': p}).status_code, 400)


if __name__ == '__main__':
    unittest.main()
