"""Regression tests for audit Batch 1–3 fixes."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]

import dynamic_economy as de
import enhancements as enh
import industry as ind
import local_store
import sample_data
import valuation_currency as vc
from upgrade.data_bridge import DEFAULTS, supplement
from upgrade.engine import evaluate


class AuditFixesTests(unittest.TestCase):
    def test_stagflation_scenario_phase_and_wacc_sign(self):
        fake_snap = {
            "as_of": "2026-11-23",
            "china": {"gdp": 4.6, "gdp_hist": [5.0, 4.8, 4.6], "cpi_yoy": 0.2, "cpi_hist": [0.5, 0.3, 0.2]},
            "usa": {"gdp": 2.5, "cpi_yoy": 2.6},
            "fx": {"usdcny": 7.1},
        }
        with patch.object(de, "fetch_macro", return_value=fake_snap):
            res = de.run_scenario(preset="滞胀", sector="软件/云计算", name="测试软件")
        self.assertEqual(res["phase"], "滞胀")
        self.assertEqual(res["phase_label"], "增长降／通胀升")
        # Rate hike (+50bp) must increase WACC (+0.20pp), not lower it.
        self.assertGreater(res["stock"]["wacc_delta_pp"], 0)
        self.assertAlmostEqual(res["stock"]["wacc_delta_pp"], 0.20, places=2)

    def test_path_dcf_avoids_double_counting_burn_and_supports_buybacks(self):
        stock = {"sector": "一般", "currency": "CNY", "shares": 100, "net_income": -10, "net_debt": 0}
        # Equity-funded cash burn (future_shares=110 > 100): Year 1 -10 burn offset by issuance proceeds
        a_dilute = {
            **DEFAULTS, "wacc": 0.10, "terminal_growth": 0.0,
            "future_shares": 110, "funding_basis": "股权增发覆盖前期现金消耗",
            "fcff_path": [{"year": 1, "fcff": -10, "source": "fixture"}, {"year": 2, "fcff": 30, "source": "fixture"}],
        }
        res_d = evaluate(stock, a_dilute)
        m_d = next(m for m in res_d["models"] if m["model"] == "路径DCF")
        self.assertEqual(m_d["status"], "ok")
        self.assertAlmostEqual(m_d["effective_inputs"]["equity_issuance_pv"], 10 / 1.1, places=6)
        expected = (30 / 1.21 + (30 / 0.10) / 1.21) / 110
        self.assertAlmostEqual(m_d["value"], expected, places=4)

        # Share buyback (future_shares=90 < 100) must be accepted
        a_buyback = {
            **DEFAULTS, "wacc": 0.10, "terminal_growth": 0.0,
            "future_shares": 90, "funding_basis": "自有现金回购注销 10% 股本",
            "fcff_path": [{"year": 1, "fcff": 20, "source": "fixture"}, {"year": 2, "fcff": 30, "source": "fixture"}],
        }
        res_b = evaluate(stock, a_buyback)
        m_b = next(m for m in res_b["models"] if m["model"] == "路径DCF")
        self.assertEqual(m_b["status"], "ok")

    def test_sotp_adjusted_ebita_scenarios_survive(self):
        stock = {
            "sector": "平台", "currency": "CNY", "financial_currency": "CNY", "report_date": "2026-03-31",
            "shares": 100, "net_debt": 30, "equity_bridge_adjustment": 20, "net_income": 50,
            "segment_disclosure_reference": {"metric": "ADJUSTED_EBITA", "rows": [{"id": "cloud", "name": "Cloud", "amount": 100}]},
        }
        part = {
            "name": "Cloud", "reference_id": "cloud", "metric": "ADJUSTED_EBITA", "amount": 100,
            "multiple": 10, "multiple_metric": "EV/ADJUSTED_EBITA", "multiple_source": "fixture",
            "years": 0, "discount_rate": 0.1, "source": "annual", "period": "2026-03-31", "currency": "CNY",
        }
        a = {**DEFAULTS, "company_type": "转型", "holding_discount": 0, "corporate_cost_pv": 10, "segments": [part]}
        res = evaluate(stock, a)
        sotp = next(m for m in res["models"] if m["model"] == "SOTP")
        self.assertEqual(sotp["status"], "ok")
        self.assertTrue(all(sc["status"] == "ok" for sc in sotp["scenarios"]))

    def test_convert_model_converts_unfloored_value(self):
        stock = {"market": "HK", "currency": "HKD", "financial_currency": "CNY", "price": 10.0}
        fx = {"status": "converted", "rate": 1.1, "from_currency": "CNY", "to_currency": "HKD", "provider": "ECB", "date": "2026-11-20"}
        item = {"model": "rNPV", "status": "ok", "value": 0.0, "unfloored_value": -5.0}
        with patch("hk_fx.conversion", return_value=fx):
            out = vc.convert_model(stock, item)
        self.assertEqual(out["currency"], "HKD")
        self.assertEqual(out["original_unfloored_value"], -5.0)
        self.assertAlmostEqual(out["unfloored_value"], -5.5, places=4)

    def test_moutai_sample_completeness_and_net_cash_survival(self):
        s = supplement(sample_data.get_sample("600519"))
        res = evaluate(s, s["default_assumptions"])
        by_model = {m["model"]: m for m in res["models"]}
        for name in ("DCF", "DDM", "PE", "PB", "EV/EBITDA"):
            self.assertEqual(by_model[name]["status"], "ok", f"{name} should compute on 600519 sample")
        card = ind.industry_card(s, {})
        self.assertIsNotNone(card["current_pe"])
        surv = enh.survival_timeline(s, {})
        self.assertNotIn("债务连锁", " ".join(t["chain"] for t in surv["timeline"]))

    def test_local_store_wal_and_indexed_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "test.sqlite3"
            with patch.object(local_store, "DB", db):
                rid1 = local_store.add_record("business_research", {"v": 1})
                rid2 = local_store.add_record("business_research", {"v": 2})
                self.assertEqual(local_store.get_record("business_research", rid1)["payload"]["v"], 1)
                self.assertEqual(local_store.latest_record("business_research")["id"], rid2)
                with local_store.connection() as c:
                    mode = c.execute("PRAGMA journal_mode").fetchone()[0]
                self.assertEqual(mode.lower(), "wal")


if __name__ == "__main__":
    unittest.main()
