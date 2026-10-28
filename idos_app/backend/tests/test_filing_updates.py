import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from datetime import date
import local_store
import filing_updates as f
from research_pack import build, get
from raw_evidence import capture

class FinancialUpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        p=patch.object(local_store,'DB',Path(self.tmp.name)/'test.db');p.start();self.addCleanup(p.stop)
        bridge=patch('upgrade.data_bridge.BASE',Path(self.tmp.name));bridge.start();self.addCleanup(bridge.stop)
        f._CACHE.clear()

    def stock(self,code='601899',end='2025-12-31',start='2025-01-01'):
        hk=len(code)==5
        row={'REPORT_DATE':end,'START_DATE':start,'REPORT_TYPE':'年报','CURRENCY':'人民币','DATE_TYPE_CODE':'001','SECURITY_CODE':code}
        refs=capture(code,'真实接口合同的隔离测试样本',{k:[dict(row)] for k in ['利润表','资产负债表','现金流量表','报告列表']})
        return dict(code=code,fetched_at=local_store.now(),report_date=end,financial_currency='CNY',data_source='live',revenue=100,net_income=10,equity=80,shares=10,ocf=20,capex=5,net_debt=30,raw_reports=refs)

    def test_annual_alignment_and_non_calendar_hk_year(self):
        for s in [self.stock(), self.stock('09988','2026-03-31','2025-04-01')]:
            self.assertFalse(f.alignment(s)['issues'])

    def test_quarter_missing_table_recovery_and_wrong_currency_blocked(self):
        s=self.stock()
        for change in [dict(report_date='2026-09-30'),dict(raw_reports=s['raw_reports'][:1]),dict(snapshot_recovery=True),dict(financial_currency=None),dict(shares=0)]:
            self.assertTrue(f.alignment(dict(s,**change))['issues'])
        self.assertTrue(f.alignment(self.stock('09988','2026-03-31','2026-01-01'))['issues'])
        self.assertTrue(f.alignment(dict(self.stock('09988','2026-03-31','2025-04-01'),financial_currency='HKD'))['issues'])

    def test_same_end_different_flow_start_and_field_currency_rejected(self):
        s=self.stock();s['field_provenance']={'ocf':{'period':'2025-12-31','start':'2025-07-01','currency':'HKD'}}
        issues=f.alignment(s)['issues'];self.assertTrue(any('年度流量' in x for x in issues));self.assertTrue(any('币种' in x for x in issues))

    def test_immutable_preview_confirm_and_stale_proposal(self):
        s=self.stock();base=build(s)['id'];new=copy.deepcopy(s);new['net_income']=11
        with patch('upgrade.data_bridge.load_stock',return_value=new):p=f.preview(base)
        self.assertEqual(p['status'],'ready');self.assertEqual(get(base)['stock'],s)
        updated=f.confirm(p['id'],base);self.assertEqual(updated['net_income'],11);self.assertEqual(updated['financial_update']['kind'],'financial')
        with self.assertRaisesRegex(ValueError,'快照已改变'):f.confirm(p['id'],'different')
        with patch.object(f.time,'time',return_value=p['created_at']+901):
            with self.assertRaisesRegex(ValueError,'15 分钟'):f.confirm(p['id'],base)
        self.assertEqual(get(base)['stock'],s)

    def test_quote_only_update_is_separate_and_unchanged_cannot_confirm(self):
        s=self.stock();base=build(s)['id']
        with patch('upgrade.data_bridge.load_stock',return_value=dict(s,price=999)):
            p=f.preview(base);self.assertEqual(p['status'],'ready');self.assertEqual(p['kind'],'quote_only')
            self.assertEqual(f.confirm(p['id'],base)['net_income'],s['net_income'])
        with patch('upgrade.data_bridge.load_stock',return_value=s):p=f.preview(base)
        self.assertEqual(p['status'],'unchanged')
        with self.assertRaisesRegex(ValueError,'未通过'):f.confirm(p['id'],base)
        with patch('upgrade.data_bridge.load_stock',return_value=dict(s,ocf=None)):
            p=f.preview(base);self.assertEqual(p['status'],'blocked')
            self.assertTrue(any('丢失' in x for x in p['alignment']['issues']))

    def test_no_rollback_or_user_overrides(self):
        s=self.stock();base=build(s)['id']
        with patch('upgrade.data_bridge.load_stock',return_value=self.stock(end='2024-12-31',start='2024-01-01')):
            self.assertEqual(f.preview(base)['status'],'blocked')
        base=build(dict(s,user_overrides=['net_income']))['id']
        with patch('upgrade.data_bridge.load_stock',return_value=s):self.assertEqual(f.preview(base)['status'],'blocked')

    def test_alibaba_fiscal_year_not_calendar_year_and_site_date_not_publication(self):
        props={'QuarterlyData':[{'documentTitle':'June Quarter 2026 Results','documentPublishTimeLocal':'August 27, 2026','urls':{'presentationUrl':'https://data.alibabagroup.com/q.pdf'}}],
            'dataListDatas':[{'documentTitle':'FY 2026 Annual Report','urls':{'pdf':'https://data.alibabagroup.com/a.pdf'}},{'documentTitle':'FY 2026 Interim Report','urls':{'pdf':'https://data.alibabagroup.com/i.pdf'}},{'documentTitle':'FY 2027 Annual Report','urls':{'pdf':'https://evil.test/a.pdf'}}]}
        rows=f.alibaba_links('<script>window.__ICE_PAGE_PROPS__='+json.dumps(props)+';</script>')
        self.assertEqual([r['reporting_period'] for r in rows],['2026-06-30','2026-03-31','2025-09-30']);self.assertTrue(all(r['published_at'] is None for r in rows))

    def test_discovery_failure_unknown_hk_and_cache_are_explicit(self):
        with patch('web_research.retrieve',side_effect=ValueError('目录不可用')):
            d=f.discover('00700');self.assertEqual(d['status'],'partial');self.assertTrue(d['failures'])
        self.assertEqual(f.discover('09999')['status'],'partial')
        with patch('a_share_disclosures.documents',return_value=[]) as fetch:
            a=f.discover('601899');b=f.discover('601899');self.assertEqual(fetch.call_count,1)
            b['scope']='changed';self.assertNotEqual(f.discover('601899')['scope'],'changed')

    def test_a_share_quarters_opt_in_preserves_original_worker_scope(self):
        import a_share_disclosures as a
        raw=json.dumps({'data':{'list':[{'art_code':'AN123','codes':[{'stock_code':'601899'}],'title':'2026年第三季度报告','notice_date':'2026-10-24'}]}})
        with patch('web_research.retrieve',return_value=('url','json',raw)):
            self.assertFalse(a.documents('601899',date(2026,10,28)))
            r=a.documents('601899',date(2026,10,28),include_quarters=True)
            self.assertEqual(r[0]['reporting_period'],'2026-09-30')

    def test_mixed_hk_row_and_stale_annex_are_not_masked_by_valid_rows(self):
        s=self.stock('00700')
        s['raw_reports']=[r for r in s['raw_reports'] if r['table']!='现金流量表']+capture('00700','接口',{'现金流量表':[
            {'REPORT_DATE':'2025-12-31','START_DATE':'2025-01-01','DATE_TYPE_CODE':'001','SECURITY_CODE':'00700'},
            {'REPORT_DATE':'2025-12-31','START_DATE':'2025-07-01','DATE_TYPE_CODE':'001','SECURITY_CODE':'00700'}]})
        self.assertTrue(any('非完整年度' in x for x in f.alignment(s)['issues']))
        s=self.stock();s['right_of_use_additions']=1;s['field_provenance']={'right_of_use_additions':{'observation_period':'2024-12-31'}}
        self.assertTrue(any('期间' in x for x in f.alignment(s)['issues']))

    def test_manual_discovery_refresh_bypasses_short_cache(self):
        with patch('a_share_disclosures.documents',return_value=[]) as fetch:
            f.discover('601899');f.discover('601899');f.discover('601899',True)
            self.assertEqual(fetch.call_count,2)

    def test_preview_checks_previously_working_models(self):
        s=self.stock();base=build(s)['id'];candidate=dict(s,net_income=11)
        with patch('upgrade.data_bridge.load_stock',return_value=candidate),patch('upgrade.research.enrich',side_effect=[
            {'models':[{'model':'DCF','status':'ok'}]},{'models':[{'model':'DCF','status':'missing','reason':'资本开支口径丢失'}]}]):
            p=f.preview(base)
        self.assertEqual(p['status'],'blocked');self.assertTrue(any('DCF' in x for x in p['alignment']['issues']))

    def test_quote_and_share_dates_do_not_borrow_financial_year(self):
        s=self.stock();s['field_provenance']={'equity':{'observation_period':'2025-12-31','start':'2025-12-31'}}
        self.assertFalse(f.alignment(s)['issues'])
        base=build(dict(s,data_source='sample'))['id']
        with patch('upgrade.data_bridge.load_stock') as load:
            with self.assertRaisesRegex(ValueError,'离线样例'):f.preview(base)
            load.assert_not_called()
        self.assertEqual(f.metric_period(s,'shares'),'股数时点待核验')
        self.assertEqual(f.metric_period(dict(s,shares_as_of='2026-10-28'),'shares'),'2026-10-28')
        self.assertEqual(f.metric_period(dict(s,dps_period='TTM'),'dps'),'TTM')

    def test_candidate_cannot_be_read_or_recovered_before_confirmation(self):
        from recent_snapshot import recover
        from upgrade.data_bridge import BASE
        from datetime import datetime,timezone
        s=self.stock();s.update(price=10,fetched_at=datetime.now(timezone.utc).isoformat())
        base=build(s)['id'];candidate=dict(s,net_income=12)
        with patch('upgrade.data_bridge.load_stock',return_value=candidate) as fetch:
            p=f.preview(base,{'peer_pe':17},{'inventory_days':80})
        self.assertFalse(fetch.call_args.kwargs['cache_write'])
        with self.assertRaises(ValueError):get(p['candidate_pack_id'])
        recovered=recover('601899','接口失败');self.assertEqual(recovered['net_income'],10)
        self.assertFalse((BASE/'cache'/'research-v14-601899.json').exists())
        with self.assertRaisesRegex(ValueError,'参数已改变'):f.confirm(p['id'],base,{'peer_pe':18},{'inventory_days':80})
        self.assertFalse((BASE/'cache'/'research-v14-601899.json').exists())
        f.confirm(p['id'],base,{'peer_pe':17},{'inventory_days':80})
        self.assertEqual(get(p['candidate_pack_id'])['stock']['net_income'],12)
        self.assertEqual(json.loads((BASE/'cache'/'research-v14-601899.json').read_text())['net_income'],12)

    def test_user_parameters_and_channel_go_into_both_comparisons(self):
        s=self.stock();base=build(s)['id'];a={'growth':.14,'wacc':.12,'cashflow_basis':'strict'};channel={'inventory_days':95}
        with patch('upgrade.data_bridge.load_stock',return_value=dict(s,net_income=11)),patch('upgrade.research.enrich',return_value={'models':[]}) as calc:
            p=f.preview(base,a,channel)
        self.assertEqual(p['valuation_context'],{'assumptions':a,'channel':channel})
        for call in calc.call_args_list:self.assertEqual(call.args[1:3],(a,channel))

    def test_live_discovery_freezes_into_valuation_without_changing_old_metadata(self):
        from upgrade.research_review import freshness
        scan={'code':'00700','checked_at':'2026-10-28T12:00:00+00:00','scope':'腾讯官方目录','failures':[],
              'records':[{'reporting_period':'2026-06-30','title':'中报','report_type':'半年度','url':'https://www.tencent.com/interim.pdf'}]}
        sid=local_store.add_record('disclosure_scan',scan)
        s=dict(self.stock('00700'),disclosure_scan_id=sid)
        self.assertEqual(freshness(s,'2026-10-28')['status'],'newer_disclosure')
        self.assertEqual(freshness(dict(s,code='09988'),'2026-10-28')['scope'],'仅比对已人工核验的公告目录；不是实时全市场披露扫描。核验日期随来源记录保留。')
        self.assertEqual(freshness(s,'2026-10-27')['status'],'unverified')
        self.assertEqual(freshness(self.stock('00700'),'2026-10-28')['status'],'unverified')

    def test_out_of_date_confirmation_cannot_roll_back_official_cache(self):
        from upgrade.data_bridge import publish_stock,BASE
        s=self.stock();s['fetched_at']='2026-10-28T12:00:00+00:00';publish_stock(s)
        with self.assertRaisesRegex(ValueError,'更新的正式'):publish_stock(dict(s,net_income=9,fetched_at='2026-10-28T11:00:00+00:00'))
        self.assertEqual(json.loads((BASE/'cache'/'research-v14-601899.json').read_text())['net_income'],10)

    def test_actual_provider_adapter_can_fetch_without_touching_cache(self):
        from upgrade.data_bridge import load_stock,publish_stock,BASE
        from types import SimpleNamespace
        s=self.stock();s.update(price=10,fetched_at='2026-10-28T12:00:00+00:00')
        publish_stock(s);path=BASE/'cache'/'research-v14-601899.json';original=path.read_bytes()
        new=dict(s,net_income=12,fetched_at='2026-10-28T12:01:00+00:00')
        with patch('upgrade.data_bridge.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=json.dumps(new),stderr='')):
            result=load_stock('601899','live',True,cache_write=False)
        self.assertEqual(result['net_income'],12);self.assertEqual(path.read_bytes(),original)

    def test_same_payload_candidate_and_official_ids_cannot_collide(self):
        s=self.stock();candidate=build(s,staged=True);official=build(s)
        self.assertNotEqual(candidate['id'],official['id'])
        with self.assertRaises(ValueError):get(candidate['id'])
        self.assertEqual(get(official['id'])['stock'],s)
        self.assertEqual(build(s,staged=True)['id'],candidate['id'])

    def test_malformed_context_is_rejected_before_fetch(self):
        base=build(self.stock())['id']
        for a in [{'scenarios':[]},{'scenarios':{'base':None}},{'scenarios':{'base':{'assumptions':[]}}},{'wacc':float('nan')}]:
            with patch('upgrade.data_bridge.load_stock') as fetch:
                with self.assertRaises(ValueError):f.preview(base,a,{})
                fetch.assert_not_called()

    def test_invalid_explicit_period_is_not_silently_ignored(self):
        s=self.stock();s['field_provenance']={'ocf':{'period':'2025-02-30'}}
        self.assertTrue(any('期间无效' in x for x in f.alignment(s)['issues']))

    def test_invalid_timestamp_cannot_bypass_cache_ordering(self):
        from upgrade.data_bridge import publish_stock,BASE
        s=self.stock();publish_stock(s);path=BASE/'cache'/'research-v14-601899.json';before=path.read_bytes()
        for stamp in [None,'','invalid','2026-10-28T12:00:00']:
            with self.assertRaises(ValueError):publish_stock(dict(s,net_income=999,fetched_at=stamp),require_timestamp=True)
            self.assertEqual(path.read_bytes(),before)

    def test_failed_publication_does_not_promote_candidate(self):
        s=self.stock();base=build(s)['id']
        with patch('upgrade.data_bridge.load_stock',return_value=dict(s,net_income=12)):p=f.preview(base)
        with patch('upgrade.data_bridge.publish_stock',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):f.confirm(p['id'],base)
        with self.assertRaises(ValueError):get(p['candidate_pack_id'])
        self.assertEqual(get(base)['stock'],s)

    def test_share_and_dividend_evidence_do_not_invent_report_period(self):
        s=self.stock();s['dps']=1;pack=build(s)
        evidence={e['metric']:e for e in pack['evidence']}
        self.assertIsNone(evidence['shares']['period']);self.assertIsNone(evidence['dps']['period'])
        s.update(shares_as_of='2026-10-28',dps_period='TTM');p=build(s)
        evidence={e['metric']:e for e in p['evidence']}
        self.assertEqual(evidence['shares']['period'],'2026-10-28');self.assertEqual(evidence['dps']['period'],'TTM')

    def test_radar_preserves_each_models_own_currency(self):
        from research_pack import scan
        with patch('upgrade.data_bridge.load_stock',return_value=self.stock()),patch('upgrade.engine.evaluate',return_value={'currency':'CNY','models':[{'model':'DDM','status':'ok','value':1,'currency':'HKD'}]}):
            result=scan(['601899'])
        self.assertEqual(result['items'][0]['models'][0]['currency'],'HKD')

    def test_update_api_bad_json_and_oversized_body_return_client_errors(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from discovery_api import router
        app=FastAPI();app.include_router(router);client=TestClient(app)
        for route in ('preview','confirm'):
            for body,expected in [('{',400),('[]',400),('x'*65537,413)]:
                with patch('filing_updates.preview') as preview,patch('filing_updates.confirm') as confirm:
                    response=client.post('/api/financial-updates/'+route,content=body,headers={'Content-Type':'application/json'})
                self.assertEqual(response.status_code,expected);preview.assert_not_called();confirm.assert_not_called()

    def test_pre_upgrade_candidate_does_not_block_normal_snapshot_after_upgrade(self):
        s=self.stock();legacy=build(s)['id']
        with local_store.connection() as c:c.execute("UPDATE records SET kind='research_pack_candidate' WHERE id=?",(legacy,))
        official=build(s)['id'];self.assertNotEqual(official,legacy)
        self.assertEqual(build(s)['id'],official)
        with self.assertRaises(ValueError):get(legacy)
        self.assertEqual(get(official)['stock'],s)

    def test_database_promotion_failure_cannot_publish_cache_first(self):
        from contextlib import contextmanager
        import sqlite3
        s=self.stock();base=build(s)['id']
        with patch('upgrade.data_bridge.load_stock',return_value=dict(s,net_income=12)):p=f.preview(base)
        original=local_store.connection
        class RejectPromotion:
            def __init__(self,c):self.c=c
            def execute(self,sql,args=()):
                if sql.startswith('UPDATE records SET kind='):raise sqlite3.OperationalError('write failed')
                return self.c.execute(sql,args)
        @contextmanager
        def failing_connection():
            with original() as c:yield RejectPromotion(c)
        with patch.object(local_store,'connection',failing_connection),patch('upgrade.data_bridge.publish_stock') as publish:
            with self.assertRaises(sqlite3.OperationalError):f.confirm(p['id'],base)
            publish.assert_not_called()
        with self.assertRaises(ValueError):get(p['candidate_pack_id'])

    def test_confirmation_storage_errors_return_retryable_message(self):
        import sqlite3
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from discovery_api import router
        app=FastAPI();app.include_router(router);client=TestClient(app)
        for error in [sqlite3.OperationalError('internal database path'),OSError('internal disk path')]:
            with patch('filing_updates.confirm',side_effect=error):
                response=client.post('/api/financial-updates/confirm',json={'id':'id','base_pack_id':'base','assumptions':{},'channel':{}})
            self.assertEqual(response.status_code,503);self.assertNotIn('internal',response.text)

    def test_new_fetch_time_cannot_roll_financial_period_back(self):
        from upgrade.data_bridge import publish_stock,BASE
        s=self.stock();s['fetched_at']='2026-10-28T12:00:00+00:00';publish_stock(s)
        path=BASE/'cache'/'research-v14-601899.json';original=path.read_bytes()
        for period in ['2024-12-31',None,'invalid']:
            with self.assertRaisesRegex(ValueError,'财报期间'):publish_stock(dict(s,report_date=period,fetched_at='2026-10-28T12:01:00+00:00'))
            self.assertEqual(path.read_bytes(),original)

    def test_malformed_old_cache_can_be_replaced_by_valid_source_snapshot(self):
        from upgrade.data_bridge import publish_stock,BASE
        s=self.stock();path=BASE/'cache'/'research-v14-601899.json';path.parent.mkdir(parents=True)
        for raw in ['{','[]','null']:
            path.write_text(raw);publish_stock(s,require_timestamp=True)
            self.assertEqual(json.loads(path.read_text())['net_income'],s['net_income'])
