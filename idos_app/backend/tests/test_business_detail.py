import copy
import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import business_research as br


def payload():
    p=br.default_input('UE_TEST');p['company'].update(period='2026-01',currency='CNY',unit='订单',report_version='isolated-report')
    for s in p['stages'].values():s.update(period='2026-01',currency='CNY',unit='订单',volume=100,unit_price=10,variable_cost_per_unit=4,fixed_cost=500)
    p['operating_detail']={'stages':{'current':{'scope':{'period':'2026-01','currency':'CNY','unit':'订单'},
      'costs':[{'name':'材料','kind':'unit_variable','amount':2},{'name':'履约','kind':'unit_variable','amount':2},{'name':'租金人工','kind':'period_fixed','amount':500}],
      'complete':{'unit_variable':True,'period_fixed':True},
      'driver':{'mode':'retail','values':{'daily_visitors':20,'conversion':.5,'operating_days':10}}}}}
    return p


def cashrow(month='2026-01',**kwargs):
    return {'month':month,'stage':'current','volume':100,'unit_price':10,'variable_cost_per_unit':4,
      'fixed_cost':500,'expansion_cost':0,'tax_cash':0,'maintenance_capex':0,'growth_capex':0,
      'working_capital_increase':0,'financing_cash_flow':0,**kwargs}


def withcash(rows,opening=500,investment=200):
    p=payload();p['operating_detail']['cash_path']={'currency':'CNY','unit':'订单','opening_cash':opening,'initial_investment':investment,'rows':rows};return p


class BusinessDetailTests(unittest.TestCase):
    def test_optional_detail_never_changes_legacy_core(self):
        p=payload();old=copy.deepcopy(p);del old['operating_detail'];before=copy.deepcopy(p)
        a,b=br.build(old),br.build(p)
        for key in ('ue','market','calculations','issues','summary','status'):self.assertEqual(a[key],b[key],key)
        self.assertEqual(p,before);self.assertNotEqual(a['content_hash'],b['content_hash'])
        self.assertEqual(br.build(b['input'])['content_hash'],b['content_hash'])

    def test_complete_costs_and_driver_reconcile_but_do_not_apply(self):
        r=br.build(payload());d=r['operating_detail']['stages']['current']
        self.assertEqual(d['derived'],{'volume':100,'variable_cost_per_unit':4,'fixed_cost':500})
        self.assertTrue(all(row['difference']==0 for row in d['reconciliation']))
        self.assertEqual(r['ue']['current']['metrics']['operating_profit'],100)

    def test_partial_missing_costs_and_unconfirmed_scope_are_not_zero(self):
        p=payload();s=p['operating_detail']['stages']['current'];s['complete']['unit_variable']=False
        self.assertNotIn('variable_cost_per_unit',br.build(p)['operating_detail']['stages']['current']['derived'])
        s['costs'][0]['amount']=None
        self.assertIsNone(br.build(p)['operating_detail']['stages']['current']['cost_subtotals']['unit_variable'])
        s['scope']['currency']='HKD';self.assertEqual(br.build(p)['operating_detail']['stages']['current']['derived'],{})

    def test_zero_is_explicit_and_supported(self):
        p=payload();s=p['operating_detail']['stages']['current'];s['driver']['values']['daily_visitors']=0;s['costs'][0]['amount']=0
        d=br.build(p)['operating_detail']['stages']['current'];self.assertEqual(d['derived']['volume'],0);self.assertEqual(d['derived']['variable_cost_per_unit'],2)

    def test_wrong_driver_unit_and_days_block_derived_volume(self):
        p=payload();s=p['operating_detail']['stages']['current'];s['driver']={'mode':'restaurant','values':{'tables':10,'turns_per_day':2,'guests_per_table':3,'operating_days':30}}
        self.assertNotIn('volume',br.build(p)['operating_detail']['stages']['current']['derived'])
        s['driver']={'mode':'retail','values':{'daily_visitors':20,'conversion':.5,'operating_days':32}}
        self.assertNotIn('volume',br.build(p)['operating_detail']['stages']['current']['derived'])

    def test_manufacturing_and_capacity_warning(self):
        p=payload();p['stages']['current'].update(unit='件',capacity_units=10)
        s=p['operating_detail']['stages']['current'];s['scope']['unit']='件';s['driver']={'mode':'manufacturing','values':{'daily_capacity':100,'utilization':.5,'yield_rate':.8,'operating_days':10}}
        d=br.build(p)['operating_detail']['stages']['current'];self.assertEqual(d['driver_volume'],400);self.assertTrue(any('产能' in x for x in d['issues']))

    def test_dynamic_cash_does_not_count_financing_as_project_payback(self):
        p=withcash([cashrow(financing_cash_flow=1000),cashrow('2026-02')]);r=br.build(p)['operating_detail']['cash_path']
        self.assertEqual(r['rows'][0]['cash_balance'],1400);self.assertEqual(r['rows'][0]['cumulative_project_cash'],-100)
        self.assertEqual(r['summary']['first_project_recovery_month'],'2026-02');self.assertEqual(r['summary']['ending_cash'],1500)

    def test_growth_capex_working_capital_release_and_funding_gap(self):
        p=withcash([cashrow(growth_capex=1000,working_capital_increase=-50)],opening=0,investment=100)
        c=br.build(p)['operating_detail']['cash_path'];self.assertEqual(c['rows'][0]['project_cash_flow'],-850);self.assertEqual(c['summary']['peak_funding_gap'],950)
        self.assertIsNone(c['summary']['first_project_recovery_month'])

    def test_first_recovery_can_reverse_after_expansion(self):
        p=withcash([cashrow(),cashrow('2026-02',growth_capex=1000)],investment=50)
        c=br.build(p)['operating_detail']['cash_path'];self.assertEqual(c['summary']['first_project_recovery_month'],'2026-01');self.assertTrue(c['summary']['reversed_after_recovery'])

    def test_missing_value_or_month_breaks_cumulative_chain(self):
        for rows in ([cashrow(tax_cash=None),cashrow('2026-02')],[cashrow(),cashrow('2026-03')],[cashrow(),cashrow('2026-01')]):
            c=br.build(withcash(rows))['operating_detail']['cash_path'];self.assertEqual(c['status'],'partial');self.assertEqual(c['summary'],{});self.assertIsNone(c['rows'][-1]['cash_balance'])

    def test_missing_opening_cash_keeps_single_month_but_no_cumulative(self):
        c=br.build(withcash([cashrow()],opening=None))['operating_detail']['cash_path'];self.assertEqual(c['rows'][0]['project_cash_flow'],100);self.assertIsNone(c['rows'][0]['cash_balance'])

    def test_currency_or_stage_mismatch_never_produces_cash_amounts(self):
        p=withcash([cashrow()]);p['operating_detail']['cash_path']['currency']='HKD';c=br.build(p)['operating_detail']['cash_path'];self.assertIsNone(c['rows'][0]['project_cash_flow'])
        p=withcash([cashrow(stage='mature')]);p['stages']['mature']['unit']='件';self.assertIsNone(br.build(p)['operating_detail']['cash_path']['rows'][0]['cash_balance'])

    def test_bad_numbers_sources_and_sizes_rejected(self):
        for value in (True,'1',float('nan'),float('inf'),-1):
            p=payload();p['operating_detail']['stages']['current']['costs'][0]['amount']=value
            with self.assertRaises(ValueError):br.build(p)
        p=payload();p['operating_detail']['stages']['current']['driver']['values']['conversion']=1.01
        with self.assertRaises(ValueError):br.build(p)
        p=payload();p['operating_detail']['stages']['current']['costs'][0]['source']={'kind':'reported','source':'https://example.invalid'}
        with self.assertRaises(ValueError):br.build(p)
        p=withcash([cashrow()]*61)
        with self.assertRaises(ValueError):br.build(p)

    def test_export_keeps_monthly_inputs_sources_and_limitations(self):
        p=withcash([cashrow()]);p['operating_detail']['stages']['current']['costs'][0]['source']={'kind':'assumption','note':'隔离测试原料假设'}
        r=br.build(p);text=br.render_markdown(r);self.assertIn('隔离测试原料假设',text);self.assertIn('2026-01',text);self.assertIn('融资不计入项目回本',text);self.assertIn('动态现金路径摘要',br.render_summary(r))

    def test_export_cash_table_is_structured_and_target_renderers_escape_text(self):
        import business_detail
        from pdf_report import _md_to_flowables, _styles
        from reportlab.platypus import Table
        from report_export import _inline_html
        p=withcash([cashrow()]);p['operating_detail']['stages']['current']['costs'][0]['source']={'kind':'assumption','note':"原文'引号' <script>内容</script> & 文本"}
        text=business_detail.markdown(br.build(p))
        self.assertIn('| 月份 | 状态 | 项目现金近似 | 融资净流入 | 现金余额 | 累计项目现金 |\n|---|---|---|---|---|---|\n| 2026-01 | 当前 |',text)
        self.assertNotIn('&#x27;',text);self.assertNotIn('#### ',text)
        self.assertIn("原文'引号'",text)
        self.assertNotIn('<script>',_inline_html(text));self.assertIn('&lt;script&gt;',_inline_html(text))
        tables=[item for item in _md_to_flowables(text,_styles()) if isinstance(item,Table)]
        self.assertEqual(len(tables),1);self.assertEqual(len(tables[0]._cellvalues),2)

    def test_financial_institutions_remain_not_applicable(self):
        p=withcash([cashrow()]);p['company']['template']='financial';r=br.build(p)
        self.assertEqual(r['operating_detail']['status'],'not_applicable');self.assertEqual(r['calculations'],[])

class BusinessDetailPersistenceTests(unittest.TestCase):
    def test_new_detail_round_trips_without_recalculation_and_old_report_is_not_modified(self):
        import tempfile
        from unittest.mock import patch
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import local_store,business_api
        with tempfile.TemporaryDirectory() as t,patch.object(local_store,'DB',Path(t)/'isolated.sqlite3'):
            app=FastAPI();app.include_router(business_api.router);client=TestClient(app,base_url='http://127.0.0.1:8042')
            bound={'company':{'code':'UE_TEST'},'version':'isolated-report'};before=copy.deepcopy(bound)
            with patch('business_api._report',return_value=bound):
                response=client.post('/api/business/calculate',json={'input':withcash([cashrow()]),'save':True})
                self.assertEqual(response.status_code,200,response.text)
            saved=response.json();self.assertEqual(bound,before)
            with patch('business_research.build') as rebuild:
                read=client.get('/api/business/versions/'+saved['id']).json()['payload'];rebuild.assert_not_called()
            self.assertEqual(read['operating_detail'],saved['result']['operating_detail'])
            self.assertEqual(read['input']['operating_detail'],saved['result']['input']['operating_detail'])
            self.assertEqual(len(local_store.records('business_research')),1)
