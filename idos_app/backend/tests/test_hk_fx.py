"""Same-snapshot HKD display, original financials, and no approximate FX."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
from hk_fx import parse, conversion, SOURCE
from valuation_currency import currency_context
from upgrade.engine import evaluate, evaluate_base
from upgrade.data_bridge import DEFAULTS
from unified_valuation import simulate
import data_provider
import hk_fx


def xml(day='2026-10-23', extra=''):
    return (f'<Envelope xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube><Cube time="{day}">'
            '<Cube currency="CNY" rate="7.5"/><Cube currency="HKD" rate="9"/><Cube currency="USD" rate="1.2"/>'
            +extra+'</Cube></Cube></Envelope>').encode()


def stock(**kwargs):
    return dict({'code':'00700','market':'HK','sector':'消费','currency':'HKD','financial_currency':'CNY',
        'valuation_currency':'CNY','price':30,'shares':100,'net_income':50,'revenue':500,'equity':200,
        'fcff':100,'fcf':80,'net_debt':10,'ebitda':100,'dps':1,'dps_currency':'HKD','as_of':'2026/10/26 11:59:59',
        'valuation_fx':parse(xml(),'2026-10-26')},**kwargs)


class HKFXTests(unittest.TestCase):
    def test_reference_cross_direction_and_date(self):
        s=stock();r=conversion(s,'CNY')
        self.assertEqual(r['rate'],1.2);self.assertEqual(r['source'],SOURCE)
        self.assertEqual(r['date'],'2026-10-23');self.assertEqual(conversion(s,'USD')['rate'],7.5)
        for day in ('2026-10-01','2026-10-27'):
            with self.assertRaises(ValueError):parse(xml(day),'2026-10-26')
        with self.assertRaises(ValueError):parse(xml(extra='<Cube currency="HKD" rate="0"/>'),'2026-10-26')
        with self.assertRaises(ValueError):parse(xml().replace(b'rate="7.5"',b'rate="NaN"'),'2026-10-26')

    def test_all_financial_models_convert_final_values_only(self):
        s=stock();before=copy.deepcopy(s);original=evaluate_base({**s,'valuation_fx':None},DEFAULTS)
        result=evaluate_base(s,DEFAULTS)
        for old,new in zip(original['models'],result['models']):
            self.assertEqual(new['status'],old['status'])
            if old['status']!='ok':continue
            self.assertEqual(new['currency'],'HKD')
            if new['model']=='DDM':self.assertEqual(new['value'],old['value']);self.assertNotIn('original_value',new)
            else:self.assertAlmostEqual(new['value'],old['value']*1.2,places=3);self.assertEqual(new['original_value'],old['value'])
            self.assertEqual(new.get('effective_inputs'),old.get('effective_inputs'))
            self.assertEqual(new.get('forecast_cashflows'),old.get('forecast_cashflows'))
        self.assertEqual(s,before)

    def test_cny_dividend_converts_but_unknown_does_not(self):
        s=stock(dps_currency='CNY');row=evaluate_base(s,DEFAULTS,locked_route=('一般企业',['DDM']))['models'][0]
        self.assertEqual(row['calculation_currency'],'CNY');self.assertEqual(row['currency'],'HKD')
        row=evaluate_base(stock(dps_currency='UNKNOWN'),DEFAULTS,locked_route=('一般企业',['DDM']))['models'][0]
        self.assertNotEqual(row['status'],'ok')

    def test_unreliable_rates_preserve_original_without_comparison(self):
        for changes in ({'date':'2026-01-01'},{'date':'2026-10-27'},{'source':'https://example.com/fx'},
                        {'base':'USD'},{'rates':{'HKD':0,'CNY':7.5}}, {'rates':{'HKD':True,'CNY':7.5}}):
            s=stock();s['valuation_fx'].update(changes)
            row=evaluate_base(s,DEFAULTS,locked_route=('一般企业',['PE']))['models'][0]
            self.assertEqual(row['status'],'ok');self.assertEqual(row['currency'],'CNY');self.assertFalse(row['price_comparable'])
            self.assertEqual(row['value'],10)
        self.assertEqual(conversion(stock(as_of='2025-01-01'),'CNY')['status'],'unavailable')
        for invalid in (None,False,'invalid',[] ):
            self.assertEqual(conversion(stock(valuation_fx=invalid),'CNY')['status'],'unavailable')

    def test_official_source_failure_has_no_estimated_rate(self):
        with patch.object(hk_fx,'_cache',None),patch.object(hk_fx,'_until',0),patch.object(hk_fx.requests,'get',side_effect=TimeoutError):
            fx=hk_fx.fetch()
        self.assertEqual(fx['status'],'unavailable');self.assertNotIn('rates',fx)
        row=evaluate_base(stock(valuation_fx=fx),DEFAULTS,locked_route=('一般企业',['PE']))['models'][0]
        self.assertEqual(row['value'],10);self.assertEqual(row['currency'],'CNY');self.assertFalse(row['price_comparable'])

    def test_recompute_simulation_frozen_fx_and_same_draws(self):
        s=stock();before=copy.deepcopy(s)
        with patch('hk_fx.fetch',side_effect=AssertionError('recompute must not fetch FX')):
            original=simulate({**s,'valuation_fx':None},runs=30,model='PE')
            result=simulate(s,runs=30,model='PE')
        self.assertTrue(currency_context(s,result)['price_comparable'])
        self.assertEqual(result['histogram']['counts'],original['histogram']['counts'])
        for key in ('p5','p10','p50','p90','p95'):self.assertAlmostEqual(result['scenarios'][key],original['scenarios'][key]*1.2,places=3)
        self.assertEqual(result['scenarios']['current_price'],30)
        self.assertEqual(s,before)

    def test_scenarios_sensitivity_and_reverse_metrics_use_consistent_currency(self):
        s=stock();result=evaluate(s,DEFAULTS)
        pe=next(m for m in result['models'] if m['model']=='PE')
        self.assertEqual(pe['market_metric']['value'],50) # HKD 3000 / 1.2 / CNY 50
        self.assertEqual(pe['reverse_valuation']['status'],'solved')
        self.assertEqual(pe['reverse_valuation']['implied_net_income'],125)
        self.assertTrue(pe['reverse_valuation']['unit'].startswith('CNY'))
        self.assertAlmostEqual(pe['reverse_valuation']['forward_price'],30)
        self.assertTrue(all(x['currency']=='HKD' for x in pe['scenarios']))
        self.assertTrue(all(x['calculation_currency']=='CNY' for x in pe['scenarios']))
        step=next(x for x in pe['sensitivity'] if x['parameter']=='peer_pe')
        self.assertAlmostEqual(step['delta'],.12)

    def test_dcf_inverse_negative_boundary_uses_same_frozen_fx(self):
        from upgrade.implied_expectations import solve
        s=stock(fcff=163,net_debt=265,equity_bridge_adjustment=87,shares=9,price=388)
        r=solve('DCF',s,DEFAULTS,None,'一般企业',evaluate_base)
        self.assertEqual(r['status'],'solved')
        self.assertLessEqual(r['relative_error'],.001)
        self.assertAlmostEqual(r['forward_price'],388,places=2)

    def test_a_and_us_values_are_unchanged_even_if_fx_attached(self):
        for market,ccy in [('A','CNY'),('US','USD')]:
            s=stock(market=market,currency=ccy,financial_currency=ccy,valuation_currency=ccy,dps_currency=ccy)
            a=evaluate_base(s,DEFAULTS);b=evaluate_base({**s,'valuation_fx':None},DEFAULTS)
            self.assertEqual(a,b)

    def test_bank_advanced_models_and_stress_keep_original_inputs(self):
        from stress import run_stress
        s=stock(ordinary_bvps=2)
        a={**DEFAULTS,'forward_profit':60,'forward_years':3,'peer_ev_sales':3}
        for model in ('PB-ROE','RIM','Forward PE','Forward PEG','EV/Sales'):
            old=evaluate_base({**s,'valuation_fx':None},a,locked_route=('一般企业',[model]))['models'][0]
            new=evaluate_base(s,a,locked_route=('一般企业',[model]))['models'][0]
            self.assertEqual(new['status'],'ok');self.assertEqual(new['currency'],'HKD')
            self.assertAlmostEqual(new['value'],old['value']*1.2,places=3)
            self.assertEqual(new.get('schedule'),old.get('schedule'))
        baseline=simulate(s,runs=30,model='PE')
        neutral=run_stress(s,baseline,{})
        self.assertEqual(neutral['baseline_scenarios'],neutral['stressed_scenarios'])
        shock=run_stress(s,baseline,{'multiple_mult':.8})
        self.assertEqual(shock['currency'],'HKD');self.assertTrue(shock['price_comparable'])
        self.assertAlmostEqual(shock['delta']['p50_delta_pct'],-20,places=2)

    def test_history_keeps_each_period_currency_and_unknown_capex(self):
        rows=[{'REPORT_DATE':day,'STD_ITEM_NAME':name,'AMOUNT':amount} for day in ('2025-12-31','2024-12-31')
              for name,amount in [('营业额',100),('股东应占溢利',10),('股东权益',50),('经营业务现金净额',20)]]
        class AK:
            def stock_financial_hk_report_em(self,**kwargs):return pd.DataFrame(rows)
            def stock_hk_dividend_payout_em(self,**kwargs):raise AssertionError('dividends do not establish reporting currency')
            def stock_hk_financial_indicator_em(self,**kwargs):raise AssertionError("no latest shares in history")
        metadata=[{'REPORT_LIST':[{'REPORT_DATE':'2025-12-31','CURRENCY':'人民币'},{'REPORT_DATE':'2024-12-31','CURRENCY':'美元'}]}]
        with patch.object(data_provider,'_lazy_akshare',return_value=AK()),patch.object(data_provider,'_dc_get',return_value=metadata),patch('hk_fx.fetch',side_effect=AssertionError('no latest FX in history')):
            result=data_provider.fetch_hk_financial_history('00700')
        self.assertEqual([r['financial_currency'] for r in result['history']],['USD','CNY'])
        self.assertTrue(all(r['revenue']==100 and r['net_income']==10 and r['fcf'] is None for r in result['history']))
        self.assertIn('不',result['fx_note'])

if __name__=='__main__':unittest.main()
