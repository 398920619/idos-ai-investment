import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import local_store
import research_data
import research_freshness as freshness


class ResearchDataTests(unittest.TestCase):
    def test_source_scoped_points_and_as_of(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(local_store, 'DB', Path(folder)/'research.sqlite'):
            current = research_data.search('中国潮玩零售额', '2026-11-23')
            self.assertEqual({r['value'] for r in current if r['period']=='2025'}, {676.9, 825, 875})
            self.assertEqual({r['kind'] for r in current if r['value']==825}, {'forecast'})
            prior = research_data.search('中国潮玩零售额', '2026-03-28')
            self.assertEqual([r['value'] for r in prior], [676.9])
            value = next(r for r in current if r['value']==875)
            self.assertEqual(research_data.detail(value['id'], '2026-11-23')['observation'], value)
            with self.assertRaises(LookupError):
                research_data.detail(value['id'], '2026-03-28')

    def test_current_materials_limit_brokers_and_keep_originals(self):
        def source(stamp, kind='券商研报'):
            return {'published_at':stamp, 'kind':kind}
        original = source('2024-11-23', '官方年报原文')
        stale, future = source('2025-11-22'), source('2026-11-24')
        fresh, secondary = source('2026-06-01'), source('2026-03-01')
        collection = {'documents':[stale, secondary, original, future, fresh]}
        active = freshness.for_current_claims(collection, date(2026, 11, 23))
        self.assertEqual(active['documents'], [original, fresh, secondary])
        self.assertEqual(len(collection['documents']), 5)

    def test_report_references_obey_the_historical_cutoff_in_shanghai(self):
        import json

        with tempfile.TemporaryDirectory() as folder, patch.object(local_store, 'DB', Path(folder)/'research.sqlite'):
            value = next(r for r in research_data.search('中国潮玩零售额', '2026-11-23') if r['value']==875)
            with local_store.connection() as connection:
                for version, created in (
                    ('before', '2026-11-23T15:59:00+00:00'),
                    ('after', '2026-11-23T16:01:00+00:00'),
                ):
                    payload = {'company': {'code': '09992'}, 'version': version,
                               'industry_panorama': {'observation_ids': [value['id']]}}
                    connection.execute('INSERT INTO records VALUES(?,?,?,?,?)',
                                       (version, 'report', json.dumps(payload), created, created))
            past = research_data.detail(value['id'], '2026-11-23')
            self.assertEqual([r['version'] for r in past['reports']], ['before'])
            current = research_data.detail(value['id'], '2026-11-24')
            self.assertEqual([r['version'] for r in current['reports']], ['after', 'before'])
            self.assertEqual(current['reports'][0]['created_on'], '2026-11-24')

    def test_cpi_ingest_uses_local_day_at_midnight(self):
        from macro_trend import US_CPI_MOM

        source = {'fetched_at':'2026-11-23T16:01:00+00:00', 'status':'live',
                  'source':'https://fred.stlouisfed.org/data/CPIAUCSL', 'series_id':'CPIAUCSL',
                  'rows':[{'period':'2026-08','value':0.4}]}
        with tempfile.TemporaryDirectory() as folder, patch.object(local_store, 'DB', Path(folder)/'research.sqlite'):
            research_data.ingest_us_cpi({'dated_us':{US_CPI_MOM:source}})
            yesterday = research_data.search(as_of='2026-11-23', series='us_cpi_mom')
            today = research_data.search(as_of='2026-11-24', series='us_cpi_mom')
            self.assertNotIn('2026-08', [r['period'] for r in yesterday])
            self.assertIn('2026-08', [r['period'] for r in today])

    def test_new_disclosure_flags_claim_by_section_and_date(self):
        report = {'company': {'as_of':'2025-01-01'}}
        sections = [{'key':'competition','title':'竞争判断','items':[
            {'claim':'假定同行仍扩张','source_details':[{'published_at':'2025-01-01'}]},
            {'claim':'新版本已纳入对应变化','source_details':[{'published_at':'2025-02-01'}]},
        ]}, {'key':'policy','title':'政策','items':[{'claim':'无关联'}]}]
        releases = [{'title':'同行季度业绩更新','url':'https://example.com/results','published_at':'2025-02-01','peer':True}]
        reviews = freshness.affected(report, sections, releases)
        self.assertEqual(reviews[0]['affected'][0], {'chapter':'竞争判断','claims':['假定同行仍扩张']})
        self.assertEqual(len(reviews[0]['affected']), 2)
