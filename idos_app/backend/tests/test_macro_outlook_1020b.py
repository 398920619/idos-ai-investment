import copy
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi import FastAPI
from fastapi.testclient import TestClient
import local_store
import macro_outlook
import macro_report


class PublicOutlookTests(unittest.TestCase):
    def test_verified_projection_years_are_not_carried_into_missing_2028_cpi(self):
        result = macro_outlook.public_outlook(date(2026, 10, 20))
        self.assertEqual(result['years'], [2026, 2027, 2028])
        self.assertEqual(len(result['rows']), 22)
        far = [r for r in result['rows'] if r['target_year'] == 2028]
        self.assertEqual({r['series_id']:r['value'] for r in far}, {'cn_gdp':4.2, 'us_gdp':2.0})
        self.assertTrue(all(r['institution']=='世界银行' and r['freshness']=='older_publication' for r in far))
        self.assertFalse(any(r['metric']=='CPI' and r['target_year']==2028 for r in result['rows']))
        china = {(r['institution'], r['target_year']):r['value'] for r in result['rows'] if r['series_id'] == 'cn_gdp'}
        self.assertEqual(china[('IMF', 2027)], 4.0)
        self.assertEqual(china[('OECD', 2027)], 4.2)
        for row in result['rows']:
            self.assertTrue(urlparse(row['source_url']).hostname in ('www.imf.org', 'www.oecd.org', 'thedocs.worldbank.org'))
            self.assertLessEqual(row['published_at'], result['as_of_date'])
            self.assertTrue(row['locator'])
            self.assertEqual(row['status'], 'institution_forecast')

    def test_publications_after_as_of_cannot_leak_into_reference_view(self):
        earlier = macro_outlook.public_outlook('2026-09-22')['rows']
        self.assertEqual(len(earlier),6)
        self.assertTrue(all(r['institution']=='世界银行' for r in earlier))
        rows = macro_outlook.public_outlook('2026-10-01')['rows']
        self.assertEqual(len(rows), 14)
        self.assertTrue(all(r['institution'] in ('OECD','世界银行') for r in rows))

    def test_annual_average_cpi_is_not_december_yoy_or_pce(self):
        rows = macro_outlook.public_outlook('2026-10-20')['rows']
        us = {(r['institution'],r['target_year']):r for r in rows if r['series_id'] == 'us_cpi'}
        self.assertEqual(us[('IMF',2027)]['value'],2.8)
        self.assertEqual(us[('OECD',2027)]['value'],2.6)
        self.assertTrue(all(r['basis_id']=='annual_average_cpi' for r in us.values()))

    def test_views_are_copies_and_do_not_silently_update_catalogue(self):
        original = macro_outlook.public_outlook('2026-10-20')
        changed = copy.deepcopy(original);changed['rows'][0]['value'] = 999
        self.assertEqual(macro_outlook.public_outlook('2026-10-20'),original)
        self.assertIn('不是实时', original['refresh_policy'])
        self.assertEqual(original['primary_status'],'not_established')

    def test_invalid_api_date_is_a_client_error(self):
        app = FastAPI();app.include_router(macro_outlook.router)
        with TestClient(app) as client:
            self.assertEqual(client.get('/api/economy/outlook?as_of=not-a-date').status_code,400)
            response = client.get('/api/economy/outlook?as_of=2026-10-20')
            self.assertEqual(response.status_code,200)
            self.assertFalse(response.json()['ai_called'])

    def test_export_freezes_reference_separately_and_does_not_modify_forecast(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(local_store,'DB',Path(folder)/'research.sqlite3'):
            snapshot = {'snapshot':{'中国':{'GDP':0}},'rolling_forecast':{
                'record_id':'unchanged-statistical-version','series':[{'id':'cn_gdp','name':'中国GDP',
                    'basis':'Q4累计同比','frequency':'quarterly','current_year':[], 'path':[], 'validation':[],
                    'annual':[{'year':2026,'value':5.35,'basis':'Q4累计同比'},{'year':2027,'value':6.15,'basis':'Q4累计同比'},{'year':2028,'value':6.22,'basis':'Q4累计同比'}]}]}}
            before = copy.deepcopy(snapshot)
            public = macro_outlook.public_outlook('2026-10-20')
            report = macro_report.build(snapshot,public)
            self.assertEqual(snapshot,before)
            public['rows'][0]['value']=999
            stored=local_store.records('macro_report')[0]['payload']
            self.assertNotEqual(stored['public_outlook']['rows'][0]['value'],999)
            self.assertEqual(stored['snapshot']['rolling_forecast']['record_id'],'unchanged-statistical-version')
            self.assertIn('2028年',report['markdown'])
            self.assertIn('本版未收录可核对机构原值',report['markdown'])
            self.assertIn('非主判断',report['markdown'])
            self.assertIn('| --- | --- | --- | --- |\n| 2026年',report['markdown'])
            self.assertIn('GDP：0.00',report['markdown'])


if __name__ == '__main__':unittest.main()
