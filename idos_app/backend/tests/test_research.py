import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from upgrade.engine import evaluate, route
from upgrade.data_bridge import sample_stock, DEFAULTS
from research_chat import converse, validate_filters


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.s = {"sector": "制造", "currency": "CNY", "shares": 100, "net_income": -10, "revenue": 500, "ebitda": 100, "net_debt": 50}
        self.a = {**DEFAULTS, "forward_profit": 50, "forward_years": 2}

    def test_loss_high_pe_and_bank_routes(self):
        self.assertIn("Forward PE", route(self.s, self.a)[1])
        self.assertIn("DCF", route({**self.s, "net_income": 1, "price": 3}, self.a)[1])
        self.assertEqual(route({**self.s, "sector": "银行"}, self.a)[1][:2], ["PB-ROE", "RIM"])
        self.assertIn("DCF", route({**self.s, "sector": "一般", "net_income": 100, "price": 3}, self.a)[1])

    def test_forward_discount_and_pe_value(self):
        r = evaluate(self.s, self.a)
        m = next(m for m in r["models"] if m["model"] == "Forward PE")
        self.assertAlmostEqual(m["value"], 50/100*20/1.1**2, places=4)
        self.assertEqual(m["effective_inputs"]["采用PE"], 20)
        self.assertIsNone(m["weighted_value"])
        self.assertEqual(len(m["scenarios"]), 4)

    def test_weighted_scenarios_require_explicit_probabilities(self):
        a = {**self.a, "scenario_probabilities": {"bear": .2, "base": .5, "bull": .3}, "probability_basis": "test"}
        m = evaluate(self.s, a)["models"][0]
        self.assertAlmostEqual(m["weighted_value"], sum(x["value"]*x["probability"] for x in m["scenarios"][:3]), places=4)
        a["scenario_probabilities"]["base"] = .9
        with self.assertRaises(ValueError): evaluate(self.s, a)
        with self.assertRaises(ValueError): evaluate(self.s, {**self.a, "scenario_probabilities": {"bear": .2, "base": .5, "bull": .3}})

    def test_sotp_debt_once_and_mixed_basis_rejected(self):
        a = {**self.a, "company_type": "转型", "holding_discount": 0, "corporate_cost_pv": 10, "segments": [{"name": "A", "metric": "EBITDA", "amount": 100, "multiple": 10, "years": 0, "discount_rate": .1, "source": "test"}]}
        r = evaluate(self.s, a)
        self.assertEqual(r["models"][0]["value"], (1000-10-50)/100)
        a["segments"][0]["metric"] = "PE"
        self.assertEqual(evaluate(self.s, a)["models"][0]["status"], "missing")

    def test_rnpv_cost_not_probability_adjusted_twice(self):
        a = {**self.a, "company_type": "生物科技", "corporate_cost_pv": 0, "wacc": .1, "pipelines": [{"name": "X", "source": "test", "success_probability": .5, "cashflows": [{"year": 1, "success_fcff": 300, "expected_cost": 40}]}]}
        m = evaluate(self.s, a)["models"][0]
        self.assertAlmostEqual(m["value"], ((.5*300-40)/1.1-50)/100, places=4)
        a["pipelines"][0]["success_probability"] = 0
        m = evaluate(self.s, a)["models"][0]
        self.assertEqual(m["value"], 0)
        self.assertLess(m["unfloored_value"], 0)

    def test_no_mutation_tail_reproducible(self):
        s, a = copy.deepcopy(self.s), {**self.a, "simulate_tail": True}
        before = copy.deepcopy(a)
        r = evaluate(s, a)
        self.assertEqual(r, evaluate(s, a))
        self.assertEqual(s, self.s)
        self.assertEqual(a, before)
        for m in r["models"]:
            d = m["distribution"]
            self.assertEqual(d["valid"]+d["invalid"], 300)
            if d["invalid"]: self.assertIsNone(d["quantiles"])

    def test_defaults_not_industry_evidence_and_user_changes(self):
        s = sample_stock("600519")
        s["user_overrides"] = ["net_income"]
        r = evaluate(s, s["default_assumptions"])
        m = next(m for m in r["models"] if m["model"] == "PE")
        pe = next(e for e in m["evidence"] if e["key"] == "peer_pe")
        self.assertEqual(pe["value"], 20)
        self.assertEqual(pe["kind"], "默认研究假设")
        self.assertIn("不能称为行业均值", pe["reason"])
        self.assertIn("用户改写", m["evidence"][0]["kind"])

    def test_route_stays_fixed_in_user_scenario(self):
        a = {**self.a, "scenarios": {"bull": {"stock": {"net_income": 500}}}}
        r = evaluate(self.s, a)
        for name in ('EV/EBITDA','Forward PE','Forward PEG'):
            self.assertEqual(next(m for m in r['models'] if m['model']==name)['scenarios'][2]['status'],'ok')
        self.assertTrue(all(len(m['scenarios'])==4 for m in r['models']))

    def test_malformed_structures_and_missing_forecasts(self):
        for bad in [None, [1], "oops"]:
            with self.assertRaises(ValueError): evaluate(self.s, {**self.a, "segments": bad})
        r = evaluate(self.s, DEFAULTS)
        self.assertEqual(next(m for m in r["models"] if m["model"]=="Forward PE")["status"], "missing")

    def test_legacy_entry_blocked_for_loss_even_positive_fcf(self):
        from discovery_api import legacy_valuation
        with patch("valuation.run_valuation", side_effect=AssertionError("must not call legacy")):
            result = legacy_valuation({**self.s, "fcf": 100, "price": 10})
        self.assertEqual(result["model"], "EV/EBITDA")
        self.assertIsNotNone(result["scenarios"])
        self.assertIn("Forward PE", result["selection"]["applicable"])

    def test_base_override_is_displayed_value(self):
        a = {**self.a, "scenarios": {"base": {"assumptions": {"peer_pe": 30}}}}
        m = next(m for m in evaluate(self.s, a)["models"] if m["model"]=="Forward PE")
        self.assertEqual(m["value"], m["scenarios"][1]["value"])
        self.assertAlmostEqual(m["value"], 50/100*30/1.1**2, places=4)

    def test_peer_statistics_exclusions_and_median(self):
        from peer_reference import summarize
        t = {**self.s, "code": "T", "report_date": "2025-12-31", "price": 20}
        stocks = [{**t, "code": str(i), "net_income": profit} for i,profit in enumerate([100,200,400,-1])]
        r = summarize(stocks, t, "live")
        stat = r["statistics"]["peer_pe"]
        self.assertEqual(stat["count"], 3)
        self.assertEqual(stat["median"], 10)
        self.assertTrue(stat["usable"])
        self.assertTrue(any(x.get("metric")=="peer_pe" for x in r["excluded"]))
        stocks[0]["report_date"]="2026-06-30"
        self.assertFalse(summarize(stocks,t,"live")["statistics"]["peer_pe"]["usable"])

    def test_local_chat_filters_and_no_live_fallback(self):
        r = converse({"message": "筛选", "mode": "sample", "codes": ["600519"], "use_ai": False, "filters": {"min_roe": 100}})
        self.assertEqual(r["items"], [])
        self.assertEqual(len(r["excluded"]), 1)
        self.assertEqual(r["status"], "local_only")
        with patch("research_chat.load_stock", side_effect=ValueError("offline")):
            r = converse({"message": "分析", "mode": "live", "codes": ["600519"], "use_ai": False})
        self.assertEqual(r["universe_size"], 0)
        self.assertEqual(len(r["errors"]), 1)
        with self.assertRaises(ValueError): validate_filters({"min_roe": float("nan")})
        with self.assertRaises(ValueError): validate_filters({"execute": "anything"})

    def test_http_research_routes_and_origin_guard(self):
        from fastapi.testclient import TestClient
        import main
        client = TestClient(main.app)
        response = client.post("/api/research/chat", json={"message": "test", "codes": ["600519"], "mode": "sample", "use_ai": False})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["provider"], "local")
        for path in ("/api/research/chat", "/api/research/peers"):
            self.assertEqual(client.post(path, json={}, headers={"Origin": "https://unrelated.example"}).status_code, 403)
        self.assertEqual(client.post("/api/research/chat", json={"message": "test", "mode": "live", "use_ai": False}).status_code, 400)
        with patch("peer_reference.reference", return_value={"statistics": {}, "mode": "sample"}):
            self.assertEqual(client.post("/api/research/peers", json={}).status_code, 200)


if __name__ == "__main__": unittest.main()
