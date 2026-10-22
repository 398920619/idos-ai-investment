import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import valuation
from sample_data import get_sample

class ReviewTests(unittest.TestCase):
    def test_partial_growth_override_preserves_derived_mean(self):
        s=get_sample('600519')
        before=valuation.run_valuation(s)
        after=valuation.run_valuation(s,{'_force_growth':'dcf','dcf':{'base_growth_std':.02}})
        self.assertEqual(after['dcf']['inputs']['base_growth_mean'],before['dcf']['inputs']['base_growth_mean'])
        self.assertEqual(after['dcf']['inputs']['base_growth_std'],.02)
        self.assertEqual(after['ddm'],before['ddm'])

    def test_dual_respects_reduced_simulations(self):
        after=valuation.run_valuation(get_sample('600519'),{'dcf':{'mc_runs':200}})
        self.assertEqual(after['dcf']['inputs']['runs'],200)
        self.assertEqual(after['ddm']['inputs']['runs'],200)
        with self.assertRaises(ValueError):
            valuation.run_valuation(get_sample('600519'),{'dcf':{'mc_runs':200},'ddm':{'mc_runs':300}})

    def test_zero_roe_means_zero_growth(self):
        self.assertEqual(valuation.derive_growth({'roe':0,'payout_ratio':.5},.12)[0],0)
