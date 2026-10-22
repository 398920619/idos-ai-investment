import copy
import io
import math
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from position_sizing import kelly_scenario

INPUT = dict(win_probability=.55,gain=.2,loss=.2,kelly_fraction=.25,
             position_cap=.1,loss_budget=.02,horizon_months=12,basis="教学示例，无回测依据")


class KellyTests(unittest.TestCase):
    def test_partial_loss_is_capital_weight_not_bet_risk(self):
        r=kelly_scenario(INPUT)
        self.assertAlmostEqual(r["raw_kelly_pct"],50)
        self.assertAlmostEqual(r["fractional_target_pct"],12.5)
        self.assertAlmostEqual(r["position_pct"],10)
        self.assertAlmostEqual(r["scenario_loss_pct"],2)

    def test_classic_total_loss_bet(self):
        r=kelly_scenario({**INPUT,"win_probability":.6,"gain":1,"loss":1,"kelly_fraction":1,"position_cap":1,"loss_budget":1})
        self.assertAlmostEqual(r["position_pct"],20)

    def test_formula_maximizes_binary_log_wealth(self):
        p,u,l=.55,.2,.2
        r=kelly_scenario({**INPUT,"kelly_fraction":1,"position_cap":1,"loss_budget":1})
        f=r["position_pct"]/100
        objective=lambda x:p*math.log1p(x*u)+(1-p)*math.log1p(-x*l)
        self.assertGreater(objective(f),objective(f-.01))
        self.assertGreater(objective(f),objective(f+.01))

    def test_no_edge_and_zero_budget(self):
        for params in [{"win_probability":.4},{"win_probability":.5},{"loss_budget":0},{"position_cap":0}]:
            self.assertAlmostEqual(kelly_scenario({**INPUT,**params})["position_pct"],0)

    def test_fraction_applied_before_leverage_constraint(self):
        r=kelly_scenario({**INPUT,"gain":.3,"position_cap":1,"loss_budget":1})
        self.assertAlmostEqual(r["raw_kelly_pct"],125)
        self.assertAlmostEqual(r["position_pct"],31.25)

    def test_bad_inputs_rejected(self):
        for key,value in [("win_probability",1.01),("gain",0),("loss",0),("loss",1.1),("gain",True),("win_probability",float('nan')),("loss",1e-320),("basis",""),("kelly_fraction",2),("horizon_months",1.5)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                kelly_scenario({**INPUT,key:value})

    def test_sensitivity_and_extreme_probability(self):
        r=kelly_scenario(INPUT)
        self.assertTrue(all(x["position_pct"]<=r["position_pct"] for x in r["sensitivity"]))
        for p in [0,1]:
            self.assertTrue(math.isfinite(kelly_scenario({**INPUT,"win_probability":p})["position_pct"]))

    def test_old_map_no_longer_invents_position(self):
        import enhancements,valuation
        from sample_data import get_sample
        stock=get_sample("600519")
        r=enhancements.decision_map(valuation.run_valuation(stock),stock)
        self.assertIsNone(r["suggested_position_pct"])
        self.assertNotIn("绿色",r["zone_cn"])

    def test_trader_ignores_vote_ratio_as_probability(self):
        import expert_graph
        state={"research_bull":{"weight":9,"confidence":95},"research_bear":{"weight":1,"confidence":90},"stock":{"valuation":{"upside":50}}}
        self.assertIn("待填写",expert_graph.node_trader(state)["trader"]["position_size"])
        state["stock"]["position_sizing"]={"input":INPUT,"position_pct":99}
        self.assertIn("10.00%",expert_graph.node_trader(state)["trader"]["position_size"])

    def test_http_and_pdf_use_recomputed_inputs(self):
        from fastapi.testclient import TestClient
        import main,valuation
        from sample_data import get_sample
        client=TestClient(main.app)
        response=client.post("/api/position/kelly",json=INPUT)
        self.assertEqual(response.status_code,200)
        self.assertEqual(client.post("/api/position/kelly",json={}).status_code,400)
        stock=get_sample("600519")
        from pypdf import PdfReader
        pdf=main.pdf_report.build_pdf({"data":stock,"valuation":valuation.run_valuation(stock),"position_sizing":{"input":INPUT,"position_pct":99}})
        text="\n".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
        self.assertIn("10.00%",text)
        self.assertIn("未校准",text)


if __name__=="__main__":unittest.main()
