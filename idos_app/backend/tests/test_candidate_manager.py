import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import candidate_manager as cm
import local_store as store


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();root=Path(self.tmp.name)
        self.app=root/'app';(self.app/'static').mkdir(parents=True)
        (self.app/'static/index.html').write_text('<html><body>⑦ IDOS 五步分析报告</body></html>',encoding='utf-8')
        self.patches=[patch.object(cm,'APP',self.app),patch.object(cm,'ROOT',root/'candidates'),patch.object(store,'DB',root/'db.sqlite')]
        for p in self.patches:p.start()
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()
    def test_real_prepare_approve_and_rollback(self):
        target=self.app/'static/index.html';before=target.read_bytes()
        p=cm.prepare('report_heading');self.assertEqual(target.read_bytes(),before)
        self.assertIn('⑦ 公司研究报告',cm.preview(p['id']))
        out=cm.decision(p['id'],{'decision':'验收通过，正式启用','manifest_hash':p['manifest_hash']})
        self.assertEqual(out['status'],'enabled');self.assertNotEqual(target.read_bytes(),before)
        self.assertEqual(cm.rollback(p['id'],{'manifest_hash':p['manifest_hash']})['status'],'rolled_back')
        self.assertEqual(target.read_bytes(),before)
    def test_changed_production_invalidates_approval(self):
        p=cm.prepare('report_heading');target=self.app/'static/index.html';target.write_text('new version',encoding='utf-8')
        with self.assertRaises(ValueError):cm.decision(p['id'],{'decision':'验收通过，正式启用','manifest_hash':p['manifest_hash']})
        self.assertEqual(target.read_text(encoding='utf-8'),'new version')
    def test_tampering_or_wrong_manifest_rejected(self):
        p=cm.prepare('report_heading')
        with self.assertRaises(ValueError):cm.decision(p['id'],{'decision':'验收通过，正式启用','manifest_hash':'wrong'})
        (cm.folder(p['id'])/'after.txt').write_text('tampered',encoding='utf-8')
        with self.assertRaises(ValueError):cm.preview(p['id'])
    def test_rollback_does_not_overwrite_later_change(self):
        p=cm.prepare('report_heading');cm.decision(p['id'],{'decision':'验收通过，正式启用','manifest_hash':p['manifest_hash']})
        target=self.app/'static/index.html';target.write_text('later improvement',encoding='utf-8')
        with self.assertRaises(ValueError):cm.rollback(p['id'],{'manifest_hash':p['manifest_hash']})
        self.assertEqual(target.read_text(encoding='utf-8'),'later improvement')
    def test_deduplicated_candidate_and_scope(self):
        p=cm.prepare('report_heading');self.assertEqual(cm.prepare('report_heading')['id'],p['id'])
        self.assertEqual(len(store.records('candidate')),1)
        for path in ('../.env','backend/config.py','static/../index.html'):
            with self.assertRaises(ValueError):cm.source(path)
        with self.assertRaises(ValueError):cm.folder('../../')

    def test_record_failure_restores_source(self):
        p=cm.prepare('report_heading');target=self.app/'static/index.html';before=target.read_bytes()
        with patch.object(cm,'persist',side_effect=RuntimeError('storage unavailable')):
            with self.assertRaises(RuntimeError):cm.decision(p['id'],{'decision':'验收通过，正式启用','manifest_hash':p['manifest_hash']})
        self.assertEqual(target.read_bytes(),before)

    def test_api_rejects_foreign_origin_and_stale_manifest(self):
        from fastapi.testclient import TestClient
        import main
        client=TestClient(main.app)
        p=cm.prepare('report_heading')
        body={'decision':'验收通过，正式启用','manifest_hash':p['manifest_hash']}
        self.assertEqual(client.post('/api/studio/candidates/'+p['id']+'/decision',json=body,headers={'Origin':'https://example.com'}).status_code,403)
        self.assertEqual(client.post('/api/studio/candidates/'+p['id']+'/decision',json={**body,'manifest_hash':'old'}).status_code,400)
        self.assertIn('五步',source_text:=cm.source('static/index.html').read_text(encoding='utf-8'))
