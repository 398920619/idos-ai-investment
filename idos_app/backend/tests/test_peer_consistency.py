"""Accounting and FX regressions using explicitly synthetic inputs; no network."""
import copy
from pathlib import Path
import sys
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
from equity_bridge import market_multiples
from peer_reference import summarize
from upgrade.engine import evaluate
from upgrade.data_bridge import DEFAULTS
from hk_fx import SOURCE


def fixture(**changes):
    return dict(code='SYNTHETIC', sector='制造', price=20, shares=100,
                currency='CNY', financial_currency='CNY', report_date='20251231',
                net_income=200, equity=1000, revenue=2000, ebitda=400, net_debt=100,
                **changes)


class PeerConsistencyTests(unittest.TestCase):
    def rows(self, stock):
        target={**stock, 'code':'TARGET', 'report_date':'2025-12-31'}
        return summarize([stock], target, 'live')

    def test_common_equity_adjustments_match_page_and_reverse_forward_valuation(self):
        s=fixture(equity_bridge_adjustment=60, other_equity_instruments=100, other_equity_distributions=20)
        original=copy.deepcopy(s)
        r=self.rows(s)['statistics']
        self.assertAlmostEqual(r['peer_ev_ebitda']['median'],2160/400)
        self.assertAlmostEqual(r['peer_ev_sales']['median'],2160/2000)
        self.assertAlmostEqual(r['peer_pe']['median'],2000/180)
        self.assertAlmostEqual(r['peer_pb']['median'],2000/900)
        a={**DEFAULTS, **{k:v['median'] for k,v in r.items()}}
        models={m['model']:m for m in evaluate(s,a)['models']}
        for name,key in [('PE','peer_pe'),('PB','peer_pb'),('EV/EBITDA','peer_ev_ebitda')]:
            self.assertEqual(models[name]['value'],20)
            self.assertAlmostEqual(models[name]['market_metric']['value'],r[key]['median'],places=7)
        self.assertEqual(s,original)

    def test_signed_income_adjustment_and_explicit_ordinary_book(self):
        s=fixture(ordinary_income_adjustment=-40, ordinary_bvps=8)
        r=self.rows(s)['statistics']
        self.assertEqual(r['peer_pe']['median'],12.5)
        self.assertEqual(r['peer_pb']['median'],2.5)

    def test_unresolved_claims_block_only_ev_metrics(self):
        for extra in [{'minority_equity':50}, {'enterprise_valuation_blockers':['范围待核验']},
                      {'equity_bridge_adjustment':float('nan')}]:
            with self.subTest(extra=extra):
                r=self.rows(fixture(**extra))
                self.assertEqual(r['statistics']['peer_ev_ebitda']['count'],0)
                self.assertEqual(r['statistics']['peer_pe']['count'],1)
                self.assertTrue(any(x.get('metric')=='peer_ev_ebitda' for x in r['excluded']))

    def test_model_blocker_and_unsuitable_share_basis_never_enter_sample(self):
        r=self.rows(fixture(valuation_model_blockers={'PE':'利润范围未核验'}))
        self.assertEqual(r['statistics']['peer_pe']['count'],0)
        self.assertEqual(r['statistics']['peer_ps']['count'],1)
        for basis in ('weighted_average','free_float'):
            r=self.rows(fixture(shares_basis=basis))
            self.assertTrue(all(x['count']==0 for x in r['statistics'].values()))

    def test_hk_uses_frozen_checked_fx_and_preserves_provenance(self):
        s=fixture(market='HK', valuation_currency='CNY', as_of='2026-10-26',
                  valuation_fx={'status':'available','source':SOURCE,'base':'EUR',
                                'date':'2026-10-23','reference_date':'2026-10-26',
                                'rates':{'HKD':10,'CNY':8}})
        s['currency']='HKD';s['price']=25
        r=self.rows(s)['statistics']['peer_pe']['members'][0]
        self.assertEqual(r['value'],10)
        self.assertEqual(r['currency'],'CNY')
        self.assertEqual(r['fx_conversion']['date'],'2026-10-23')
        for fx in ({}, {**s['valuation_fx'],'date':'2026-09-01'}, {**s['valuation_fx'],'source':'unverified'}):
            self.assertTrue(all(x['count']==0 for x in self.rows({**s,'valuation_fx':fx})['statistics'].values()))

    def test_page_does_not_show_market_multiple_for_blocked_enterprise_bridge(self):
        s=fixture(enterprise_valuation_blockers=['未核验'])
        ev=next(m for m in evaluate(s,DEFAULTS)['models'] if m['model']=='EV/EBITDA')
        self.assertIsNone(ev['market_metric']['value'])
        self.assertIn('未核验',ev['market_metric']['basis'])


if __name__=='__main__':unittest.main()
