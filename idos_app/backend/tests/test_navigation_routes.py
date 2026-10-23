"""Navigation destinations serve real pages without executing research or AI."""
import json
from pathlib import Path
import subprocess
import shutil
import sys
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
from fastapi.testclient import TestClient
import main


class NavigationRouteTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Navigation contract requires the frontend Node test runtime')
    def test_task_and_reference_destinations_serve_pages(self):
        script = Path(__file__).resolve().parents[2] / 'static/site-shell.js'
        output = subprocess.check_output(['node', '-e',
            'const n=require(process.argv[1]);console.log(JSON.stringify([...n.primaryLinks,...n.secondaryLinks]));',
            str(script)], text=True)
        links = json.loads(output)
        client = TestClient(main.app)  # Do not start service schedulers.
        self.addCleanup(client.close)
        with patch.object(main.data_provider, 'get_stock_data') as data, \
             patch.object(main.pf.ai_client, 'chat') as chat:
            for label, href in links:
                with self.subTest(label=label, href=href):
                    response = client.get(href)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn('text/html', response.headers['content-type'])
                    self.assertIn('/static/site-shell.js', response.text)
            style = client.get('/static/site-shell.css')
            self.assertEqual(style.status_code, 200)
            self.assertIn('.idos-nav-primary', style.text)
            data.assert_not_called()
            chat.assert_not_called()

    def test_feedback_anchor_and_legacy_report_route_remain_available(self):
        client = TestClient(main.app)
        self.addCleanup(client.close)
        studio = client.get('/studio').text
        self.assertIn('id="feedback"', studio)
        for anchor in ('risk', 'review', 'reports', 'memory', 'upgrades'):
            self.assertIn(f'id="{anchor}"', studio)
        response = client.get('/reports?code=00700&version=fixture#report-risk', follow_redirects=False)
        self.assertEqual(response.status_code, 307)
        self.assertIn('/analysis?', response.headers['location'])
        self.assertIn('code=00700', response.headers['location'])
        self.assertIn('version=fixture', response.headers['location'])


if __name__ == '__main__':
    unittest.main()
