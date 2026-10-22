import copy
import datetime as dt
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from macro_trend import trend,clock
from us_disclosures import normalize
from financial_derivation import derive
from portfolio_risk import calculate
from decision_card import build as decision


class UpgradeTests(unittest.TestCase):
    def test_dated_trend_rejects_gaps_stale_and_noise(self):
        s={'frequency':'monthly','source':'fixture','rows':[{'period':f'2026-{m:02}','value':3+(m%2)*.01} for m in range(3,9)]}
        self.assertEqual(trend(s,dt.date(2026,10,3))['direction'],'横盘')
        gap=copy.deepcopy(s);gap['rows'][2]['period']='2026-06'
        self.assertEqual(trend(gap,dt.date(2026,10,3))['status'],'unavailable')
        self.assertEqual(trend(s,dt.date(2027,10,3))['status'],'unavailable')
        self.assertEqual(trend({**s,'status':'fallback'},dt.date(2026,10,3))['status'],'unavailable')

    def test_quarter_window_and_no_dates(self):
        s={'frequency':'quarterly','rows':[{'period':'2026Q1','value':2.5},{'period':'2026Q2','value':2.2}]}
        self.assertEqual(trend(s,dt.date(2026,10,3))['direction'],'下行')
        self.assertIsNone(clock({'usa':{'gdp':2,'gdp_hist':[1]*6,'cpi_yoy':3,'cpi_hist':[3]*6}},'US')['growth_z'])

    def test_stale_cache_cannot_form_direction(self):
        s={'frequency':'quarterly','status':'stale_cache','rows':[{'period':'2026Q1','value':2.5},{'period':'2026Q2','value':2.2}]}
        self.assertEqual(trend(s,dt.date(2026,10,3))['status'],'unavailable')

    def test_decision_retains_counterevidence_and_no_probability(self):
        stock={'research_evidence':[{'evidence':[{'claim':'fixture claim','source':'fixture','as_of':'2026-01-01','counterargument':'fixture counter','falsifier':'fixture failure','variable':'margin'}]}]}
        result=decision(stock,{})
        self.assertIn('fixture counter',result['thesis']);self.assertIn('fixture failure',result['thesis'])
        self.assertIsNone(result['confidence'])
        self.assertEqual(result['research_snapshot_id'],decision(stock,{})['research_snapshot_id'])

    def test_sec_does_not_mix_quarter_or_other_filing(self):
        annual={'start':'2025-07-01','end':'2026-06-30','form':'10-K','accn':'a','filed':'2026-07-30','val':100}
        facts={'NetCashProvidedByUsedInOperatingActivities':{'units':{'USD':[annual]}},
               'OperatingIncomeLoss':{'units':{'USD':[{**annual,'start':'2026-04-01','val':50},{**annual,'accn':'b','val':60}]}},
               'PaymentsToAcquirePropertyPlantAndEquipment':{'units':{'USD':[{**annual,'val':30}]}}}
        out=normalize({'facts':{'us-gaap':facts}},789019)
        self.assertNotIn('operating_ebit',out)
        self.assertEqual(out['capex'],30)
        self.assertEqual(out['report_year'],'财年截止 2026-06-30')

    def test_us_cashflow_bridge_never_uses_missing_interest_as_zero(self):
        s={'cashflow_derivation_method':'us_cashflow_bridge','ocf':100,'capex':30,'stock_compensation':10,'finance_lease_additions':0,'pretax_profit':100,'income_tax_expense':20}
        self.assertNotIn('fcff_estimate',derive(s))
        self.assertEqual(derive({**s,'interest_expense':5})['fcff_estimate'],64)

    def test_swap_removes_source_risk(self):
        p={'capital':100,'currency':'USD','horizon':'1y','basis':'fixture','cash_weight':.5,'cash_reserve':.1,'loss_budget':.2,
           'company_cap':1,'sector_cap':1,'country_cap':1,'liquidity_cap':1,
           'holdings':[{'code':'A','weight':.5,'sector':'tech','country':'US'}],
           'target':{'code':'B','sector':'tech','country':'US'},
           'scenarios':[{'name':'stress','source':'fixture','losses':{'A':.3},'target_loss':.4}]}
        self.assertAlmostEqual(calculate(p)['additional_weight_range'][1],.125)
        r=calculate({**p,'funding_code':'A'})
        self.assertAlmostEqual(r['additional_weight_range'][1],.5)
        self.assertAlmostEqual(r['scenarios'][0]['loss_after_addition'],.2)
        self.assertAlmostEqual(r['sensitivity']['target_losses_up_50pct_upper'],1/6)

if __name__=='__main__':unittest.main()
