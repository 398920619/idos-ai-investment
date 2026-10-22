import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from official_materials import parse_microsoft_release
from us_disclosures import normalize


class DisclosureTests(unittest.TestCase):
    def test_release_excludes_navigation_and_requires_dated_body(self):
        html='<nav>unrelated navigation</nav><div id="pressreleasecontent">July 29, 2026 '+('Annual results. '*50)+'</div>'
        result=parse_microsoft_release(html,'https://www.microsoft.com/example')
        self.assertEqual(result['published_at'],'2026-07-29')
        self.assertNotIn('navigation',result['text'])
        with self.assertRaises(ValueError):parse_microsoft_release('<nav>'+('text '*200)+'</nav>','url')
        with self.assertRaises(ValueError):parse_microsoft_release('<div id="pressreleasecontent">'+('text '*200)+'</div>','url')

    def test_annual_dps_uses_per_share_units_and_same_filing(self):
        annual={'start':'2025-07-01','end':'2026-06-30','form':'10-K','accn':'a','filed':'2026-07-30','val':100}
        facts={'NetCashProvidedByUsedInOperatingActivities':{'units':{'USD':[annual]}},
               'CommonStockDividendsPerShareDeclared':{'units':{'USD/shares':[
                   {**annual,'val':3.64},{**annual,'start':'2026-04-01','val':.91},
                   {**annual,'accn':'b','val':9,'filed':'2026-08-01'}]}}}
        result=normalize({'facts':{'us-gaap':facts}},789019)
        self.assertEqual(result['dps'],3.64)
        self.assertEqual(result['field_provenance']['dps']['unit'],'USD/shares')

    def test_recompute_keeps_snapshot_and_rejects_other_company(self):
        import main
        from fastapi.testclient import TestClient
        client=TestClient(main.app)
        stock={'code':'MSFT','price':100}
        with patch('research_pack.get',return_value={'stock':stock}),patch.object(main.data_provider,'get_stock_data',side_effect=AssertionError('must not refresh')),patch.object(main.discovery_api,'legacy_valuation',return_value={'model':'DCF'}) as value:
            response=client.post('/api/stock/recompute',json={'code':'MSFT','research_pack_id':'fixed','params':{}})
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['research_pack_id'],'fixed')
            self.assertEqual(value.call_args.args[0],stock)
            response=client.post('/api/stock/recompute',json={'code':'AAPL','research_pack_id':'fixed','params':{}})
            self.assertEqual(response.status_code,400)


if __name__=='__main__':unittest.main()
