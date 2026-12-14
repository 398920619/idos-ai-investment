import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import industry_growth as ig
import business_research as br
import business_charts


def sample():
    return {'boundary':'样本地区单一行业','currency':'CNY','basis':'净收入元','base_share':.1,
        'company_basis_confirmed':True,
        'points':[{'year':2024,'value':1000000,'kind':'actual'}],
        'scenarios':{'base':{'basis':'测试假设，非公司预测','discount_rate':.1,'terminal_growth':.02,'terminal_roic':.12,
            'years':[{'year':y,'market_growth':.08,'share':.12,'operating_margin':.2,'tax_rate':.25,
                'depreciation':100,'capex':300,'delta_nwc':200} for y in range(2025,2030)]}}}


class IndustryGrowthTests(unittest.TestCase):
    def run_model(self,p):return ig.analyse(ig.normalize(p))

    def test_market_share_reinvestment_and_terminal(self):
        p=sample();before=copy.deepcopy(p);r=self.run_model(p)['scenarios']['base']
        self.assertEqual(p,before)
        self.assertAlmostEqual(r['market_cagr'],.08)
        self.assertAlmostEqual(r['revenue_cagr'],1.08*1.2**.2-1)
        self.assertAlmostEqual(r['rows'][0]['revenue'],129600)
        self.assertAlmostEqual(r['rows'][0]['fcff'],19040)
        self.assertGreater(r['enterprise_value'],0)

    def test_missing_cash_is_not_zero(self):
        p=sample();del p['scenarios']['base']['years'][0]['capex']
        r=self.run_model(p)['scenarios']['base']
        self.assertIsNotNone(r['rows'][0]['revenue']);self.assertIsNone(r['rows'][0]['fcff'])
        self.assertIsNone(r['enterprise_value'])

    def test_retail_and_net_income_cannot_be_implicitly_mixed(self):
        p=sample();p['company_basis_confirmed']=False
        r=self.run_model(p)['scenarios']['base'];self.assertIsNone(r['rows'][0]['revenue'])
        self.assertIsNone(r['enterprise_value'])

    def test_future_forecast_does_not_become_historical_base(self):
        p=sample();p['points'].append({'year':2030,'value':9000000,'kind':'forecast'})
        self.assertEqual(self.run_model(p)['scenarios']['base']['rows'][0]['year'],2025)
        p['points'][0]['kind']='forecast'
        self.assertEqual(self.run_model(p)['scenarios']['base']['rows'],[])

    def test_duplicate_and_gap_year(self):
        p=sample();p['points']*=2
        with self.assertRaises(ValueError):ig.normalize(p)
        p=sample();p['scenarios']['base']['years'][1]['year']=2027
        r=self.run_model(p)['scenarios']['base'];self.assertEqual(len(r['rows']),1);self.assertIsNone(r['enterprise_value'])

    def test_terminal_and_capacity_guard(self):
        p=sample();p['scenarios']['base']['terminal_growth']=.11
        self.assertIsNone(self.run_model(p)['scenarios']['base']['enterprise_value'])
        p=sample();p['scenarios']['base']['years'][0]['capacity_revenue']=1
        r=self.run_model(p)['scenarios']['base'];self.assertIsNone(r['rows'][0]['fcff'])

    def test_loss_has_no_unsubstantiated_tax_benefit(self):
        p=sample();p['scenarios']['base']['years'][0]['operating_margin']=-.2
        self.assertAlmostEqual(self.run_model(p)['scenarios']['base']['rows'][0]['nopat'],-25920)

    def test_replacement_example_without_double_penetration(self):
        p=sample();p['replacement']={'customers':20000000,'old_penetration':.4,'new_penetration':.5,'replacement_years':4,'price':200}
        r=self.run_model(p)['replacement'];self.assertAlmostEqual(r['annual_sales'],800000000,delta=.001)

    def test_financial_company_not_given_fcff(self):
        r=ig.analyse(ig.normalize(sample()),True)['scenarios']['base']
        self.assertIsNone(r['enterprise_value'])

    def test_reference_forecasts_and_frozen_input_export(self):
        p=ig.public_reference('09992');n=ig.normalize(p);r=ig.analyse(n)
        self.assertEqual(n['points'][1]['kind'],'forecast')
        self.assertAlmostEqual(r['external_forecast_cagr']['cagr'],(2133/825)**.2-1)
        old=br.default_input('09992');self.assertNotIn('industry_growth',old)
        old['industry_growth']=sample();model=br.build(old)
        self.assertIn('FCFF',br.render_markdown(model));self.assertIn('行业增长推导摘要',br.render_summary(model))
        charts=business_charts.specs(model);self.assertEqual(charts[0]['kind'],'trend')
        self.assertTrue(business_charts.png(charts[0]).startswith(b'\x89PNG'))


if __name__=='__main__':unittest.main()
