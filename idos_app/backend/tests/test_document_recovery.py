import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
from pypdf.constants import UserAccessPermissions
from upgrade import documents_worker as worker
import company_research as research
import document_library
import free_research


class RecoveryTests(unittest.TestCase):
    def reader(self, encrypted=True, password_ok=1, permissions=UserAccessPermissions.EXTRACT, count=1):
        return SimpleNamespace(is_encrypted=encrypted,decrypt=lambda password:password_ok if password=='' else 0,
                               user_access_permissions=permissions,pages=[object()]*count)

    def test_public_empty_password_pdf_with_extract_permission_is_readable(self):
        reader=self.reader()
        with patch('pypdf.PdfReader',return_value=reader):self.assertIs(worker.open_reader(b'%PDF-test'),reader)

    def test_password_protected_or_copy_restricted_pdf_is_not_extracted(self):
        for reader,message in [(self.reader(password_ok=0),'打开密码'),(self.reader(permissions=UserAccessPermissions.PRINT),'不允许提取')]:
            with patch('pypdf.PdfReader',return_value=reader),self.assertRaisesRegex(ValueError,message):worker.open_reader(b'%PDF-test')

    def test_pdf_page_limit_keeps_parser_bounded(self):
        with patch('pypdf.PdfReader',return_value=self.reader(encrypted=False,count=1501)),self.assertRaisesRegex(ValueError,'1500页'):
            worker.open_reader(b'%PDF-test')

    def test_expanded_byte_limit_cache_and_hash_verification(self):
        raw=b'%PDF-'+b'x'*18000001
        import hashlib
        digest=hashlib.sha256(raw).hexdigest()
        entry={'title':'真实年报','url':'https://example.test/report.pdf','kind':'公司年报','expected_sha256':digest}
        library={'pages':[{'page':1,'text':'公司经营风险与治理披露。'*30,'status':'parsed'}]}
        with tempfile.TemporaryDirectory() as folder,patch.object(worker,'CACHE_ROOT',Path(folder)),patch.object(worker.web,'retrieve',return_value=(entry['url'],'application/pdf',raw)) as fetch,patch.object(worker,'open_reader',return_value=self.reader(encrypted=False)),patch.object(document_library,'archive',return_value=library):
            first=worker.extract_document(entry);second=worker.extract_document(entry)
            self.assertFalse(first['cache_reused']);self.assertTrue(second['cache_reused']);self.assertEqual(fetch.call_count,1)
            self.assertEqual(fetch.call_args.kwargs['limit'],96*1024*1024)
            self.assertEqual(first['content_hash'],digest)
            with self.assertRaisesRegex(ValueError,'内容发生变化'):
                worker.extract_document({**entry,'expected_sha256':'a'*64})

    def test_worker_checkpoints_keep_completed_documents_and_mark_pending(self):
        import a_share_disclosures
        docs=[{'title':'年报','url':'https://a.test/1','kind':'公司披露'},{'title':'半年报','url':'https://a.test/2','kind':'公司披露'}]
        checkpoints=[]
        with patch.object(free_research,'directory',return_value=[]),patch.object(a_share_disclosures,'documents',return_value=docs),patch.object(worker,'extract_document',side_effect=lambda d:{**d,'text':'已读取正文','content_hash':'a'*64}):
            result=worker.run('601899',lambda data:checkpoints.append(json.loads(json.dumps(data))))
        self.assertTrue(all(d['metadata_only'] for d in checkpoints[0]['documents']))
        self.assertEqual(checkpoints[1]['pending_documents'],['半年报'])
        self.assertFalse(checkpoints[1]['documents'][0].get('metadata_only',False))
        self.assertEqual(result['pending_documents'],[])

    def test_timeout_keeps_last_complete_checkpoint_ignores_truncated_line(self):
        data={'documents':[{'text':'已读取正文'},{'text':'待读取','metadata_only':True}], 'pending_documents':['年报'], 'failures':[], 'directory':[]}
        stdout=(json.dumps(data,ensure_ascii=False)+'\n{"documents":').encode()
        with patch.object(research.subprocess,'run',side_effect=subprocess.TimeoutExpired('worker',100,output=stdout)):
            result=research.filings({'code':'601899'})
        self.assertEqual(result['documents'],data['documents']);self.assertIn('超时',result['failures'][-1]['reason'])
        self.assertIn('年报',result['failures'][-1]['reason'])

    def test_success_uses_final_checkpoint_and_crash_keeps_partial(self):
        first={'documents':[{'text':'第一份'}]};last={'documents':[{'text':'完整'}],'pending_documents':[]}
        for code in [0,1]:
            stdout=json.dumps(first)+'\n'+(json.dumps(last) if code==0 else '{"error":"failed"}')
            with patch.object(research.subprocess,'run',return_value=SimpleNamespace(returncode=code,stdout=stdout)):
                result=research.filings({'code':'601899'})
            self.assertEqual(result['documents'],(last if code==0 else first)['documents'])
            if code:self.assertIn('中断',result['failures'][0]['reason'])

    def test_no_checkpoint_is_an_explicit_error(self):
        with patch.object(research.subprocess,'run',side_effect=subprocess.TimeoutExpired('worker',100,output=b'')),self.assertRaisesRegex(ValueError,'尚无可保留正文'):
            research.filings({'code':'601899'})

if __name__=='__main__':unittest.main()
