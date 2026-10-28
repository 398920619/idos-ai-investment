"""Original-statement repairs must preserve scope and unaffected models."""
import copy
import sys
import unittest
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
from hk_reviewed_statements import DOCUMENTS
from hk_disclosures import supplement
from financial_derivation import derive
from equity_bridge import ordinary_income
from upgrade.engine import evaluate_base
from upgrade.data_bridge import DEFAULTS
from upgrade.implied_expectations import solve
from unified_valuation import simulate


def statement(code='09988', **changes):
    d=DOCUMENTS[code]
    return dict({'code':code,'report_date':d['period'],'financial_currency':'CNY',
                 'currency':'CNY','sector':'一般','shares':18000000000,'price':100,
                 'cashflow_derivation_method':'hk_operating',**d['anchors'],
                 **d.get('incorrect',{})},**changes)


class StatementBatch4Tests(unittest.TestCase):
    def test_known_provider_aggregates_are_corrected_with_audit(self):
        s=statement(fcf=-54447000000);before=copy.deepcopy(s)
        r=supplement('09988',s)
        self.assertEqual(r['capex'],126937000000)
        self.assertEqual(r['equity'],1060886000000)
        self.assertEqual(r['fcf'],-50724000000)
        self.assertEqual(r['net_income'],103592000000)
        self.assertEqual(ordinary_income(r)[0],105904000000)
        self.assertEqual(len(r['statement_corrections']),3)
        self.assertEqual(r['field_provenance']['equity']['provider_value'],1068731000000)
        self.assertEqual(s,before)
        self.assertEqual(supplement('09988',r),r)

    def test_xiaomi_cash_capex_recovers_without_invented_financing(self):
        r=supplement('01810',statement('01810'))
        self.assertEqual(r['capex'],12769155000)
        self.assertEqual(r['fcf'],21373222000)
        self.assertEqual(r['lease_current']+r['lease_noncurrent'],5714237000)
        self.assertEqual(r['borrowings_total'],36123659000)
        self.assertIsNone(r.get('right_of_use_additions'))
        self.assertIsNone(r.get('net_debt'))
        self.assertEqual(r['field_provenance']['capex']['unit'],'元')
        self.assertTrue(r['field_provenance']['capex']['source'].endswith('#page=278'))

    def test_only_matching_issuer_period_currency_and_all_anchors(self):
        for code,d in DOCUMENTS.items():
            changes=[{'report_date':'2024-12-31'},{'financial_currency':'HKD'}]
            changes += [{key:None} for key in d['anchors']]
            changes += [{key:value*1000} for key,value in d['anchors'].items()]
            for change in changes:
                with self.subTest(code=code,change=change):
                    s=statement(code,**change)
                    self.assertEqual(supplement(code,s),s)
        self.assertNotIn('accounting_basis',supplement('01810',statement()))

    def test_user_values_and_unrecognized_provider_values_remain(self):
        for key in ('capex','equity','ordinary_income_adjustment'):
            for marker in ({'user_overrides':[key]}, {'field_provenance':{key:{'user_supplied':True}}}):
                s=statement(**{key:None},**marker)
                self.assertIsNone(supplement('09988',s)[key])
        r=supplement('09988',statement(capex=12,equity=34,fcf=56))
        self.assertEqual((r['capex'],r['equity'],r['fcf']),(12,34,56))

    def test_stale_derived_outputs_are_cleared_and_scope_blocks_guessed_inputs(self):
        for code in DOCUMENTS:
            s=supplement(code,statement(code,fcff=100,fcff_estimate=100,ebitda=100,
                field_provenance={k:{'kind':'DERIVED_UNVERIFIED'} for k in ('fcff','fcff_estimate','ebitda')}))
            r=derive(s)
            for k in ('fcff','fcff_estimate','ebitda'):
                if code=='09988' and k=='ebitda':
                    self.assertEqual(r[k],95164000000)
                    self.assertEqual(r['calculations'][k]['calculated_value'],95164000000)
                    continue
                self.assertIsNone(r[k])
                self.assertIn('口径待核验',r['calculations'][k]['status'])
                self.assertNotIn('新增使用权',r['calculations'][k]['formula'])
            r.update(fcff=100,ebitda=100,net_debt=0,equity_bridge_adjustment=0)
            rows=evaluate_base(r,DEFAULTS,locked_route=('一般',['DCF','路径DCF','EV/EBITDA','PE']))['models']
            for row in rows[:3]:
                self.assertNotEqual(row['status'],'ok')
                self.assertEqual(row['reason'],r['valuation_model_blockers'][row['model']])
            self.assertEqual(rows[-1]['status'],'ok')
            self.assertIsNone(simulate(r,model='DCF',runs=2)['scenarios'])

    def test_ordinary_profit_sign_metadata_and_duplicate_checks(self):
        self.assertEqual(ordinary_income(statement(ordinary_income_adjustment=-10))[0],103592000000-10)
        for meta in ({'currency':'HKD'},{'unit':'百万元'},{'observation_period':'2025-03-31'}):
            with self.assertRaises(ValueError):
                ordinary_income(statement(ordinary_income_adjustment=10,field_provenance={'ordinary_income_adjustment':meta}))
        for change in ({'ordinary_income_adjustment':float('nan')},{'other_equity_distributions':1}):
            with self.assertRaises(ValueError):ordinary_income({**supplement('09988',statement()),**change})
        self.assertEqual(ordinary_income(statement(other_equity_distributions=10))[0],103592000000-10)

    def test_pe_pb_forward_and_pe_inverse_use_corrected_common_claims(self):
        s=supplement('09988',statement())
        a={**DEFAULTS,'peer_pe':20,'peer_pb':2}
        rows=evaluate_base(s,a,locked_route=('一般',['PE','PB']))['models']
        self.assertAlmostEqual(rows[0]['value'],105904000000/18000000000*20,places=3)
        self.assertAlmostEqual(rows[1]['value'],1060886000000/18000000000*2,places=3)
        r=solve('PE',s,a,None,'一般',evaluate_base)
        self.assertEqual(r['status'],'solved')
        self.assertAlmostEqual(r['forward_price'],100,places=3)
        self.assertEqual(r['value'],90000000000)

    def test_alibaba_depreciation_is_split_without_unlocking_equity_valuation(self):
        source=statement();source.pop('code')  # fundamentals fetch has no outer quote yet
        fixed=supplement('09988',source);result=derive(fixed)
        self.assertEqual(result['depreciation_amortization'],45014000000)
        self.assertEqual(result['ebitda'],95164000000)
        self.assertEqual(len(result['field_provenance']['depreciation_amortization']['sources']),2)
        self.assertIsNone(result.get('fcff_estimate'))
        self.assertIsNone(result.get('net_debt'))
        self.assertIn('权益',result['valuation_model_blockers']['EV/EBITDA'])
        self.assertEqual(supplement('09988',fixed),fixed)

    def test_unreviewed_or_user_da_does_not_unlock_ebitda(self):
        for changes in ({'depreciation_amortization':123},
                        {'depreciation_amortization':45014000000,'user_overrides':['depreciation_amortization']},
                        {'depreciation_amortization':None,'user_overrides':['depreciation_amortization']}):
            result=derive(supplement('09988',statement(**changes)))
            self.assertFalse(result['ebitda_scope_verified'])
            self.assertIsNone(result.get('ebitda'))

    def test_alibaba_report_collection_uses_matching_primary_document(self):
        from hk_disclosures import DOCUMENTS as reports
        item=reports['09988'][0]
        self.assertEqual(item['expected_sha256'],DOCUMENTS['09988']['sha256'])
        self.assertEqual(item['reporting_period'],'2026-03-31')
        self.assertIn(238,item['required_pages'])

    def test_chat_keeps_income_adjustment_and_model_scope(self):
        import chat_agent
        s=supplement('09988',statement())
        request=chat_agent.validate_request({'message':'核对估值','page':{'stock':s,'assumptions':DEFAULTS,'dirty':False,'channel':{}}})
        cleaned=request['page']['stock']
        self.assertEqual(cleaned['ordinary_income_adjustment'],2312000000)
        self.assertEqual(cleaned['valuation_model_blockers'],s['valuation_model_blockers'])

if __name__=='__main__':unittest.main()
