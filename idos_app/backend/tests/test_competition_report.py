import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[i]) for i in (1, 2)]
from competition_analysis import build
from report_center import save_industry_correction
from report_reader import frozen_view
from research_data import detail
import local_store
import report_export


class CompetitionReportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        database = patch.object(local_store, 'DB', Path(tmp.name) / 'research.db')
        database.start()
        self.addCleanup(database.stop)

    def test_battery_uses_ranked_shares_and_does_not_infer_industry_stage(self):
        card = build('03750', '2026-11-24')
        chart = next(g for g in card['charts'] if g['title'] == '国内动力电池装车份额')
        self.assertEqual([p['value'] for p in chart['series'][1]['points']], [78.3,75.55])
        self.assertEqual(card['capacity']['stage'], '待定位')
        self.assertTrue(any(e['status'] == '试运行' for e in card['capacity']['projects']))
        prior = build('300750','2026-07-24')
        self.assertFalse(any(r['series'] == 'catl_utilization' and r['period'] == '2026H1' for r in prior['sources']))
        self.assertFalse(any(e['status'] == '试运行' for e in prior['capacity']['projects']))

    def test_revised_report_preserves_old_version_and_maps_every_observation(self):
        original = {
            'version':'v1', 'created_at':'2026-10-01T00:00:00Z', 'company':{
                'code':'09992','name':'泡泡玛特','as_of':'2026-09-30'},
            'valuation':{'currency':'HKD','models':[]}, 'sections':[],
        }
        local_store.add_record('report_candidate', original)
        self.assertNotIn('competition', frozen_view(original)['industry_panorama'])
        revised = save_industry_correction(original)
        self.assertEqual(revised['version'],save_industry_correction(original)['version'])
        self.assertEqual(revised['valuation'], original['valuation'])
        cc = revised['industry_panorama']['competition']
        self.assertIn('-50% 至 -45%', cc['horizontal']['conclusion'])
        self.assertIn('201 天',cc['vertical']['conclusion'])
        self.assertEqual(cc['capacity']['stage'],'制造端待核验')
        self.assertFalse(any(r['series'] == 'catl_cr4' for r in cc['sources']))
        for point in cc['sources']:
            self.assertEqual(detail(point['id'])['observation']['source'],point['source'])
        self.assertIn('2026Q3',report_export.markdown(revised,'main'))
        self.assertEqual(len(local_store.records('report_candidate')),2)
