"""Regression coverage for workbench -> original analysis -> report integration."""
import copy
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
import main
from sample_data import get_sample


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.bank = {**get_sample("00939"), "code": "601939", "report_date": "2025-12-31", "currency": "CNY", "price": 11.0}

    def analyze(self, stock, **extra):
        with patch.object(main.data_provider, "get_stock_data", return_value=stock) as provider, patch.object(main.ll, "build_learning_context", return_value={}):
            response = self.client.post("/api/stock/analyze", data={"code": stock["code"], "mode": "quick", **extra})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(provider.call_args.args[0], stock["code"])
            return response.json()

    def test_routes_and_private_files(self):
        for path, marker in [("/", "继续深度分析"), ("/analysis", "industryModels"), ("/workbench/app.js", "idos-industry-handoff"), ("/static/integration.js", "renderIndustryModels"), ("/static/fresh.css", "#f7f9fe")]:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn(marker, response.text)
        for path in ["/upgrade/cache/601939.json", "/workbench/data_bridge.py", "/.env"]:
            self.assertEqual(self.client.get(path).status_code, 404)

    def test_workbench_bank_api_and_invalid_request(self):
        stock = self.client.get("/api/stock", params={"query": "建设银行", "mode": "sample"}).json()
        result = self.client.post("/api/valuation", json={"stock": stock, "assumptions": stock["default_assumptions"]}).json()
        self.assertEqual([m["model"] for m in result["models"][:2]], ["PB-ROE", "RIM"])
        self.assertTrue(all(m["status"] == "ok" for m in result["models"][:2]))
        self.assertEqual(next(m for m in result['models'] if m['model']=='DCF')['status'],'not_applicable')
        self.assertEqual(self.client.post("/api/valuation", json={"stock": []}).status_code, 400)
        self.assertEqual(self.client.post("/api/valuation", content="x"*65537).status_code, 413)

    def test_bank_handoff_affects_models_without_mutating_financials(self):
        original = copy.deepcopy(self.bank)
        baseline = self.analyze(self.bank)
        changed = self.analyze(self.bank, industry_params=json.dumps({"assumptions": {"cost_equity": .12}}))
        values = lambda r: [m["value"] for m in r["industry_valuation"]["models"] if m['model'] in ('PB-ROE','RIM')]
        self.assertTrue(all(a > b for a, b in zip(values(baseline), values(changed))))
        self.assertEqual(self.bank, original)
        self.assertEqual(changed["industry_valuation"]["provenance"]["bank_model_report_date"], "2025-12-31")
        self.assertEqual(baseline["valuation"]["model"], "PB-ROE")
        self.assertTrue(baseline['valuation']['unified'])

    def test_analysis_uses_shared_monte_carlo(self):
        stock = get_sample("600519")
        from unified_valuation import simulate
        expected = simulate(stock)
        actual = self.analyze(stock)["valuation"]
        actual.pop("industry_valuation")
        self.assertEqual(actual, expected)

    def test_bank_report_context_and_pdf(self):
        result = self.analyze(self.bank)
        brief = main.pf.build_data_brief(self.bank, result["valuation"])
        local = main.pf._local_idos_report(self.bank, result["valuation"])
        self.assertIn("PB-ROE", brief)
        self.assertIn("RIM", local)
        pdf = main.pdf_report.build_pdf(result)
        self.assertTrue(pdf.startswith(b"%PDF"))
        from pypdf import PdfReader
        content = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages)
        self.assertIn("PB-ROE", content)
        self.assertIn("13.31", content)


if __name__ == "__main__":
    unittest.main()
