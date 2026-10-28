import copy
import json
import threading
import unittest
from datetime import date
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from engine import evaluate, radar, channel_check, number
from server import Handler, SAMPLE_STOCKS


class EngineTests(unittest.TestCase):
    def test_bank_constant_roe_equivalence(self):
        stock = {"sector":"银行", "equity":1000, "shares":100}
        result = evaluate(stock, {"sustainable_roe":.15,"terminal_roe":.15,"terminal_growth":.03,"cost_equity":.10,"years":5})
        self.assertAlmostEqual(result["models"][0]["value"], 10*.12/.07, places=4)
        self.assertEqual(result["models"][0]["value"],result["models"][1]["value"])
        self.assertTrue(any("同属" in w for w in result["warnings"]))

    def test_missing_book_value_is_not_inferred(self):
        result = evaluate({"sector":"银行","net_income":100,"roe":10,"shares":100}, {})
        self.assertTrue(all(x["value"] is None for x in result["models"]))

    def test_ddm_zero_growth_and_dcf_units(self):
        stock={"sector":"一般","dps":2,"net_debt":20,"shares":10}
        result=evaluate(stock,{"years":5,"growth":0,"terminal_growth":0,"wacc":.1,"cost_equity":.1,"fcff":100})
        self.assertEqual(result["models"][0]["value"],98)
        self.assertEqual(result["models"][1]["value"],20)

    def test_strict_mode_does_not_substitute_legacy_fcf(self):
        result=evaluate({"sector":"一般","fcf":100,"shares":10,"net_debt":0},{"years":5,"growth":0,"terminal_growth":0,"wacc":.1,"cashflow_basis":"strict"})
        self.assertIsNone(result["models"][0]["value"])

    def test_channel_thresholds_and_stale(self):
        channel={"wholesale_price":900,"factory_price":1000,"inventory_days":91,"contract_liability_yoy":-.21,"source":"手动核验","observed_at":date.today().isoformat()}
        result=channel_check(channel)
        self.assertEqual(result["growth_delta"],-.03)
        self.assertEqual(result["terminal_delta"],-.03)
        channel.update(wholesale_price=1000,inventory_days=90,contract_liability_yoy=-.2)
        self.assertEqual(channel_check(channel)["terminal_delta"],0)
        self.assertEqual(channel_check(channel)["growth_delta"],0)
        channel["observed_at"]="2000-01-01"
        self.assertFalse(channel_check(channel)["complete"])

    def test_liquor_missing_channel_allows_baseline(self):
        from data_bridge import DEFAULTS
        result=evaluate(SAMPLE_STOCKS["600519"],{**DEFAULTS,"cashflow_basis":"legacy"})
        self.assertGreater(result["models"][0]["value"],0)
        self.assertGreater(result["models"][1]["value"],0)
        self.assertFalse(result["channel"]["complete"])
        self.assertIn("未作渠道校正",result["models"][0]["channel_status"])

    def test_ccb_official_bvps_and_hk_currency(self):
        from data_bridge import sample_stock
        stock=sample_stock("00939")
        result=evaluate(stock,stock["default_assumptions"])
        self.assertEqual(result["currency"],"CNY")
        self.assertFalse(result["price_comparable"])
        self.assertEqual(result["models"][0]["value"],13.3062)
        self.assertEqual(result["models"][1]["value"],13.249)
        self.assertEqual(len(result["models"][1]["schedule"]),5)

    def test_channel_adjustment_has_baseline(self):
        from data_bridge import DEFAULTS
        ch={"wholesale_price":900,"factory_price":1000,"inventory_days":91,"contract_liability_yoy":-.21,"source":"测试","observed_at":date.today().isoformat()}
        result=evaluate(SAMPLE_STOCKS["600519"],{**DEFAULTS,"cashflow_basis":"legacy"},ch)
        for item in result["models"][:2]:
            self.assertGreater(item["baseline_value"],item["value"])

    def test_stale_channel_does_not_adjust_baseline(self):
        from data_bridge import DEFAULTS
        stock=SAMPLE_STOCKS["600519"]
        base=evaluate(stock,DEFAULTS)
        stale=evaluate(stock,DEFAULTS,{"wholesale_price":1,"factory_price":2,"inventory_days":100,"contract_liability_yoy":-.3,"source":"测试","observed_at":"2000-01-01"})
        self.assertEqual(base["models"][0]["value"],stale["models"][0]["value"])

    def test_invalid_channel_still_allows_baseline(self):
        from data_bridge import DEFAULTS
        result=evaluate(SAMPLE_STOCKS["600519"],DEFAULTS,{"wholesale_price":1,"factory_price":2,"inventory_days":100,"contract_liability_yoy":-.3,"source":"测试","observed_at":"bad"})
        self.assertIsNotNone(result["models"][1]["value"])

    def test_name_resolution_and_copy(self):
        from data_bridge import resolve,supplement
        self.assertEqual(resolve("建设银行"),"601939")
        self.assertEqual(resolve("建设银行H股"),"00939")
        original={"code":"00939","equity":123}
        supplement(original)
        self.assertNotIn("ordinary_bvps",original)
        with self.assertRaises(ValueError):resolve("../../etc/passwd")

    def test_provider_failure_is_explicit(self):
        from unittest.mock import patch
        from data_bridge import load_stock
        import subprocess
        with patch("data_bridge.subprocess.run",side_effect=subprocess.TimeoutExpired("test",65)), \
             patch("recent_snapshot.recover", return_value=None):
            with self.assertRaisesRegex(ValueError,"65"):
                load_stock("601939","live",refresh=True)
            fallback=load_stock("601939","auto",refresh=True)
            self.assertEqual(fallback["data_source"],"official_reference")
            self.assertIn("65",fallback["fetch_warning"])

    def test_peg_growth_percentage_units(self):
        result=evaluate({"sector":"制造","net_income":100,"shares":10},{"earnings_growth":.2,"target_peg":1})
        self.assertEqual(result["models"][0]["value"],200)

    def test_loss_routes_to_ps(self):
        result=evaluate({"sector":"软件","net_income":-1,"revenue":100,"shares":10},{"peer_ps":2})
        self.assertEqual(result["models"][0]["model"],"PS")
        self.assertEqual(result["models"][0]["value"],20)

    def test_invalid_discount_and_nonfinite(self):
        result=evaluate({"sector":"一般","dps":1},{"years":5,"growth":0,"terminal_growth":.1,"cost_equity":.1})
        self.assertIsNone(result["models"][1]["value"])
        for value in (True,float("nan"),float("inf"),"oops"):
            with self.assertRaises(ValueError):number(value,"test")

    def test_cross_model_divergence(self):
        result=evaluate({"sector":"科技","net_income":10,"revenue":100,"shares":10},{"peer_pe":10,"peer_ps":5})
        self.assertEqual(result["divergence"],4)
        self.assertTrue(any("不确定性极高" in w for w in result["warnings"]))

    def test_radar_deterministic_filter_and_no_mutation(self):
        stocks=list(SAMPLE_STOCKS.values()); before=copy.deepcopy(stocks)
        self.assertEqual(radar(stocks),radar(stocks))
        rows=radar(stocks,"银行")["items"]
        self.assertTrue(rows)
        self.assertTrue(all(r["score"] is None and r["data_source"]=="sample" for r in rows))
        self.assertEqual(stocks,before)


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.url=f"http://127.0.0.1:{cls.server.server_port}"
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def test_end_to_end(self):
        with urlopen(self.url+"/api/radar") as response:
            self.assertEqual(json.load(response)["mode"],"sample")
        req=Request(self.url+"/api/valuation",data=json.dumps({"stock":{"sector":"银行"}}).encode(),headers={"Content-Type":"application/json"})
        with urlopen(req) as response:self.assertEqual(json.load(response)["category"],"银行")
    def test_invalid_and_cross_origin(self):
        for payload,headers,expected in ((b"[]",{},400),(b"{}",{"Origin":"https://example.com"},403),(b'{"stock":{},"channel":[]}',{},400)):
            with self.assertRaises(HTTPError) as context:urlopen(Request(self.url+"/api/valuation",data=payload,headers=headers))
            self.assertEqual(context.exception.code,expected)
    def test_static_and_unknown_route(self):
        with urlopen(self.url+"/") as response:self.assertIn("机会雷达",response.read().decode())
        with self.assertRaises(HTTPError) as context:urlopen(self.url+"/../engine.py")
        self.assertEqual(context.exception.code,404)
    def test_named_bank_endpoint_offline(self):
        from urllib.parse import quote
        with urlopen(self.url+"/api/stock?mode=sample&query="+quote("建设银行")) as response:
            stock=json.load(response)
        self.assertEqual(stock["ordinary_bvps"],13.24)
        self.assertEqual(stock["code"],"601939")


if __name__ == "__main__":unittest.main()
