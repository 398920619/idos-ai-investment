import copy
import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
from equity_bridge import claims, validate_shares
from upgrade.research import advanced_value
from upgrade.engine import evaluate_base
from upgrade.data_bridge import DEFAULTS
from financial_derivation import derive
from valuation_review import report_review
from test_currency_stress_regressions import stock


class CapitalBridgeTests(unittest.TestCase):
    def test_enterprise_models_deduct_other_claims_exactly_once(self):
        cases={'EV/Sales':{'peer_ev_sales':3},
               'SOTP':{'segments':[{'name':'a','source':'annual','metric':'EBITDA','amount':100,'multiple':10,'years':0,'discount_rate':.1}], 'holding_discount':.1,'corporate_cost_pv':0},
               'rNPV':{'pipelines':[{'name':'a','source':'research','success_probability':.9,'cashflows':[{'year':1,'success_fcff':1000,'expected_cost':10}]}],'wacc':.1,'corporate_cost_pv':0}}
        s=stock();before=copy.deepcopy(s)
        for model,a in cases.items():
            with self.subTest(model=model):
                base=advanced_value(model,s,a)['value']
                adjusted=advanced_value(model,{**s,'equity_bridge_adjustment':50},a)['value']
                self.assertAlmostEqual(base-adjusted,.5,places=4)
        self.assertEqual(s,before)

    def test_known_claims_missing_adjustment_or_conflicting_basis_rejected(self):
        with self.assertRaisesRegex(ValueError,'少数股东'):claims(stock(minority_equity=20))
        for meta in ({'currency':'HKD'},{'unit':'百万元'},{'observation_period':'2024'}):
            s=stock(equity_bridge_adjustment=10,field_provenance={'net_debt':{'currency':'CNY','observation_period':'2025'},'equity_bridge_adjustment':meta})
            with self.assertRaisesRegex(ValueError,'冲突'):claims(s)
        self.assertEqual(claims(stock(equity_bridge_adjustment=0)),0)

    def test_weighted_average_shares_do_not_disable_dividend_model(self):
        s=stock(dps=1,field_provenance={'shares':{'tag':'WeightedAverageNumberOfDilutedSharesOutstanding','unit':'shares'}})
        r=evaluate_base(s,DEFAULTS,locked_route=('一般企业',['DCF','DDM','PE']))
        self.assertEqual([m['status'] for m in r['models']],['missing','ok','missing'])
        for basis in ('weighted_average','diluted_weighted_average','free_float'):
            with self.assertRaises(ValueError):validate_shares(stock(shares_basis=basis))

    def test_current_shares_not_subtracted_by_historical_treasury(self):
        from hk_disclosures import tencent_supplement
        s=stock(code='00700',report_date='2025-12-31',net_income=224842000000,cash=141041000000,operating_ebit=241562000000,shares=9000000000)
        out=tencent_supplement(s)
        self.assertEqual(out['shares'],9000000000)
        rows=out['capital_structure_reference']['rows']
        self.assertEqual(rows[1]['value'],6322000)
        self.assertEqual(rows[1]['unit'],'股')
        self.assertNotIn('nonoperating_assets_adjustment',out)
        self.assertNotIn('capital_structure_reference',tencent_supplement({**s,'report_date':'2024-12-31'}))

    def test_operating_profit_route_cannot_bypass_financing_lease_gap(self):
        s=stock(fcff=None,cashflow_derivation_method='us_cashflow_bridge',operating_ebit=100,
                normalized_tax_rate=.2,depreciation_amortization=10,capex=20,delta_operating_nwc=5)
        out=derive(s)
        self.assertIsNone(out.get('fcff'))
        self.assertIn('finance_lease_additions',out['calculations']['fcff']['missing'])
        self.assertEqual(derive({**s,'finance_lease_additions':7})['fcff'],58)
        self.assertIsNone(derive({**s,'finance_lease_additions':-1}).get('fcff'))

    def test_historical_2025_not_visible_before_original_release(self):
        import historical_research as h
        with patch.object(h,'verified_document',return_value=True),patch('historical_fx.fetch',return_value={}):
            early=h.reconstruct('09992',years=1,as_of=dt.date(2026,4,20))
            after=h.reconstruct('09992',years=1,as_of=dt.date(2026,4,22))
        self.assertEqual(early['operating_history'],[])
        row=after['operating_history'][0]
        self.assertEqual(row['published_time_hk'],'16:33')
        self.assertEqual(row['revenue'],37120052000)
        self.assertTrue(all(v is None for v in row['ddm_scenarios'].values()))
        self.assertEqual(after['coverage']['strategy_eligible_years'],0)

    def test_quality_gaps_are_actionable_without_inventing_counter_evidence(self):
        r={'collection':{'documents':[{'title':'原始文件','url':'https://example.com/doc'}]},
           'sections':[{'title':'经营','evidence':[{'claim':'增长'}]}],
           'valuation':{'models':[{'model':'DCF','evidence':[{'key':'growth','kind':'默认研究假设','source':'无外部取值证据'}]}]}}
        before=copy.deepcopy(r);out=report_review(r)
        self.assertEqual(len(out['issues']),3)
        self.assertEqual(out['issues'][1]['missing'],['替代解释','可证伪条件'])
        self.assertEqual(out['issues'][2]['missing'],['外部取值依据'])
        self.assertEqual(r,before)

    def test_debt_bridge_clears_old_aggregate_on_missing_or_mixed_components(self):
        from us_disclosures import debt_bridge
        s={'debt_current':10,'long_debt_noncurrent':20,'cash':5,'finance_lease_liability':3,'net_debt':999}
        self.assertEqual(debt_bridge(s)['net_debt'],28)
        self.assertIsNone(debt_bridge({**s,'cash':None}).get('net_debt'))
        s['field_provenance']={'cash':{'observation_period':'2024'},'debt_current':{'observation_period':'2025'}}
        self.assertIsNone(debt_bridge(s).get('net_debt'))
        self.assertEqual(s['net_debt'],999)

    def test_missing_metadata_stays_visible_without_changing_valid_arithmetic(self):
        s=stock(fcff=None,operating_ebit=100,normalized_tax_rate=.2,depreciation_amortization=10,capex=20,delta_operating_nwc=5)
        result=derive(s)
        self.assertEqual(result['fcff'],65)
        self.assertFalse(result['calculations']['fcff']['alignment_issues'])
        self.assertTrue(result['calculations']['fcff']['metadata_gaps'])

    def test_official_publication_date_only_attaches_to_exact_reviewed_document(self):
        import official_materials as o
        raw=('<a href="'+o.TENCENT_KNOWN_ANNUAL+'">2025 Annual Report</a>').encode()
        for digest,expected in [('different',None),('2a7547168077c3d9994af673125e77612e8656bc0f17ad189371d7e4088f4e98','2026-04-09')]:
            with patch.object(o.web,'retrieve',return_value=(o.TENCENT_REPORTS_INDEX,'text/html',raw)),patch('upgrade.documents_worker.extract_document',side_effect=lambda item:{**item,'text':'Tencent business financial report','content_hash':digest}):
                result=o.tencent_documents()['documents'][0]
            self.assertEqual(result['published_at'],expected)

if __name__=='__main__':unittest.main()
