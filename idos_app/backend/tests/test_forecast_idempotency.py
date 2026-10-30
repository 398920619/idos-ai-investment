"""Retry identities are isolated from formula/snapshot contents."""
import copy,json,sqlite3,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime,timedelta,timezone
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import local_store as store,research_ops as ops
class ForecastIdempotencyTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.patcher=patch.object(store,'DB',Path(self.tmp.name)/'test.db');self.patcher.start()
  self.p={'thesis':'QA isolated count','target_period':'QA','due_at':(datetime.now(timezone.utc)+timedelta(days=365)).isoformat(),'metric':'QA count','source':'QA fixture','model_version':'QA','evaluation':'QA only','data_snapshot':{'QA':True},'prediction':0,'error_tolerance':0}
 def tearDown(self):self.patcher.stop();self.tmp.cleanup()
 def counts(self):
  with store.connection()as c:return [c.execute(sql).fetchone()[0]for sql in ["SELECT COUNT(*) FROM records WHERE kind='forecast'","SELECT COUNT(*) FROM forecast_requests","SELECT COUNT(*) FROM audit WHERE action='freeze'"]]
 def test_legacy_identical_payload_retry_returns_same_id_and_single_audit(self):
  before=copy.deepcopy(self.p);a=ops.freeze(self.p);b=ops.freeze(self.p);self.assertEqual(a,b);self.assertEqual(self.counts(),[1,1,1]);self.assertEqual(self.p,before)
 def test_explicit_submission_id_retry_returns_original_snapshot(self):
  p={**self.p,'submission_id':'QA-retry'};a=ops.freeze(p);saved=store.records('forecast')[0]['payload'];self.assertEqual(ops.freeze(p),a);self.assertEqual(store.records('forecast')[0]['payload'],saved);self.assertNotIn('submission_id',saved)
 def test_different_explicit_intents_can_preserve_same_forecast_inputs(self):
  self.assertNotEqual(ops.freeze({**self.p,'submission_id':'QA-a'}),ops.freeze({**self.p,'submission_id':'QA-b'}));self.assertEqual(self.counts(),[2,2,2])
 def test_reusing_id_with_different_inputs_cannot_overwrite_original(self):
  p={**self.p,'submission_id':'QA-same'};ops.freeze(p)
  with self.assertRaisesRegex(ValueError,'输入已改变'):ops.freeze({**p,'prediction':2})
  self.assertEqual(store.records('forecast')[0]['payload']['prediction'],0);self.assertEqual(self.counts(),[1,1,1])
 def test_distinct_legacy_inputs_create_distinct_records(self):
  self.assertNotEqual(ops.freeze(self.p),ops.freeze({**self.p,'prediction':1}));self.assertEqual(self.counts(),[2,2,2])
 def test_key_order_does_not_change_retry_identity(self):
  a=ops.freeze(self.p);self.assertEqual(ops.freeze(dict(reversed(list(self.p.items())))),a)
 def test_concurrent_retries_commit_one_record_and_audit(self):
  with store.connection():pass
  with ThreadPoolExecutor(max_workers=8)as pool:ids=list(pool.map(lambda _:ops.freeze(self.p),range(20)))
  self.assertEqual(len(set(ids)),1);self.assertEqual(self.counts(),[1,1,1])
 def test_transaction_rolls_back_if_audit_insert_fails(self):
  with store.connection()as c:c.execute("CREATE TRIGGER QA_FAIL BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT,'QA failure'); END")
  with self.assertRaises(sqlite3.IntegrityError):ops.freeze(self.p)
  self.assertEqual(self.counts(),[0,0,0])
  with store.connection()as c:c.execute('DROP TRIGGER QA_FAIL')
  ops.freeze(self.p);self.assertEqual(self.counts(),[1,1,1])
 def test_retry_after_due_returns_prior_record_but_new_past_forecast_is_rejected(self):
  p={**self.p,'due_at':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()};rid=ops.freeze(p)
  class Later(datetime):
   @classmethod
   def now(cls,tz=None):return datetime.now(timezone.utc)+timedelta(days=2)
  with patch.object(ops,'datetime',Later):
   self.assertEqual(ops.freeze(p),rid)
   with self.assertRaises(ValueError):ops.freeze({**p,'thesis':'different new intent'})
 def test_existing_legacy_database_and_rows_are_preserved(self):
  store.DB.parent.mkdir(exist_ok=True)
  with sqlite3.connect(store.DB)as c:
   c.execute('CREATE TABLE records(id TEXT PRIMARY KEY,kind TEXT NOT NULL,payload TEXT NOT NULL,created_at TEXT,updated_at TEXT)');c.execute('INSERT INTO records VALUES(?,?,?,?,?)',('old','forecast','{"QA":"old frozen snapshot"}','old','old'))
  ops.freeze(self.p);self.assertEqual(next(r for r in store.records('forecast')if r['id']=='old')['payload'],{'QA':'old frozen snapshot'})
 def test_pre_upgrade_forecast_retry_reuses_old_record_without_rewriting_it(self):
  original={**self.p,'frozen_at':'QA previous version timestamp','snapshot_hash':'QA previous version hash'}
  rid=store.add_record('forecast',original);self.assertEqual(ops.freeze(self.p),rid)
  self.assertEqual(store.records('forecast')[0]['payload'],original);self.assertEqual(self.counts(),[1,0,0])
 def test_existing_historical_duplicates_are_not_merged_or_added_to_by_retry(self):
  original={**self.p,'frozen_at':'QA previous version timestamp','snapshot_hash':'QA previous version hash'}
  first=store.add_record('forecast',original);second=store.add_record('forecast',original);returned=ops.freeze(self.p)
  self.assertIn(returned,[first,second]);self.assertEqual(self.counts(),[2,0,0]);self.assertEqual(len(store.records('forecast')),2)
 def test_bad_submission_ids_and_invalid_new_inputs_still_reject(self):
  for sid in ['',False,[], 'x'*129,'not an id']:
   with self.assertRaises((ValueError,TypeError)):ops.freeze({**self.p,'submission_id':sid})
  for changed in [{'error_tolerance':-1},{'prediction':None},{'source':''}]:
   with self.assertRaises(ValueError):ops.freeze({**self.p,**changed})
  self.assertEqual(self.counts(),[0,0,0])
 def test_report_retry_does_not_consume_additional_forecast_slots(self):
  report={'company':{'code':'QA'},'version':'QA-v1','snapshot':{'QA':'not company facts'}}
  p={k:v for k,v in self.p.items()if k not in ('model_version','data_snapshot')};p.update(confirmed=True,code='QA',version='QA-v1',unit='count',falsifier='QA counter-condition')
  with patch('report_export.resolve',return_value=report):
   a=ops.freeze_report(p)
   ops.freeze_report({**p,'submission_id':'distinct-a'});ops.freeze_report({**p,'submission_id':'distinct-b'})
   self.assertEqual(ops.freeze_report(p),a)
   with self.assertRaisesRegex(ValueError,'最多冻结三个'):ops.freeze_report({**p,'submission_id':'fourth'})
  self.assertEqual(self.counts(),[3,3,3])
