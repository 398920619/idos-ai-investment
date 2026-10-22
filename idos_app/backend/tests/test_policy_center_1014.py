import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import global_policy as policy
import local_store


QUOTE='The Committee decided to maintain the target range for the federal funds rate.'
def row():
    return {**{k:'待核验，未取得公司暴露与市场价格证据' for k in ('claim','mechanism','variable','exposure_needed','falsifier','policy_state','research_direction','priced_expectations','monitor')},'quote':QUOTE}


class BeforeEffectiveDate(date):
    @classmethod
    def today(cls):
        return cls(2026,10,14)


class PolicyCenterTests(unittest.TestCase):
    def test_saved_history_can_be_read_without_web_or_ai(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(local_store,'DB',Path(temp)/'test.db'),patch('ai_client.structured_chat') as ai,patch('web_research.retrieve') as web:
            rid=local_store.add_record('policy_analysis',{'document':{'country':'USA','category':'货币','title':'old','id':'document'},'claims':[row()],'as_of':'2026-10-13T00:00:00+00:00'})
            history=policy.history('USA','货币')
            self.assertEqual(history['items'][0]['id'],rid)
            saved=policy.get_analysis(rid)
            self.assertFalse(saved['ai_called'])
            self.assertEqual(saved['claims'][0]['quote'],QUOTE)
            ai.assert_not_called();web.assert_not_called()

    def test_unknown_or_path_identifier_rejected(self):
        with self.assertRaises(ValueError):policy.get_analysis('../../database')
        with patch('global_policy.store.records',return_value=[]):
            with self.assertRaises(LookupError):policy.get_analysis('not-present')

    def test_date_comes_from_html_metadata_not_filename(self):
        soup=policy.BeautifulSoup('<html><meta name="article:published_time" content="2026-09-16T14:00:00Z"></html>','html.parser')
        self.assertEqual(policy._publication(soup)['value'],'2026-09-16')
        soup=policy.BeautifulSoup('<a href="monetary20260916a.htm">statement</a>','html.parser')
        self.assertIsNone(policy._publication(soup)['value'])

    @patch.object(policy,'date',BeforeEffectiveDate)
    def test_state_and_dates_require_continuous_source_support(self):
        text='On September 16, 2026 the Committee decided to maintain the target range. Effective October 15, 2026, this instruction applies.'
        md=policy._metadata({'state':'已生效','state_quote':'the Committee decided to maintain the target range.',
            'published_at':'2026-09-16','published_quote':'On September 16, 2026 the Committee decided',
            'effective_at':'2026-10-15','effective_quote':'Effective October 15, 2026, this instruction applies.'},text,{})
        self.assertEqual(md['published_at'],'2026-09-16')
        self.assertNotEqual(md['state'],'已生效')
        fake=policy._metadata({'state':'已生效','state_quote':'the Committee decided to maintain the target range.',
            'effective_at':'2026-09-17','effective_quote':'Effective October 15, 2026, this instruction applies.'},text,{})
        self.assertIsNone(fake['effective_at'])
        self.assertNotEqual(fake['state'],'已生效')

    def test_comparison_needs_both_original_quotes(self):
        previous='The Committee previously maintained a different target range for policy operations.'
        obj={'claims':[row()],'comparison':[{'change':'工具变化待核验','same_basis':'同工具','implication':'条件性影响',
            'current_quote':QUOTE,'previous_quote':previous}]}
        self.assertEqual(policy._validate_output(json.dumps(obj),QUOTE)['comparison'],[])
        self.assertEqual(len(policy._validate_output(json.dumps(obj),QUOTE,previous)['comparison']),1)
        obj['comparison'][0]['previous_quote']='Invented previous policy quote that is not in the source.'
        self.assertEqual(policy._validate_output(json.dumps(obj),QUOTE,previous)['comparison'],[])

    def test_claim_requires_pricing_and_monitoring_as_well_as_quote(self):
        good=row()
        self.assertIsNotNone(policy._validate_output(json.dumps({'claims':[good]}),QUOTE))
        good.pop('priced_expectations')
        self.assertIsNone(policy._validate_output(json.dumps({'claims':[good]}),QUOTE))

    def test_failed_validation_explains_the_missing_field_and_quote_error(self):
        bad=row();bad.pop('monitor');bad['quote']='Invented policy language that is not the original quote.'
        issues=policy.validation_issues(json.dumps({'claims':[bad]}),QUOTE)
        self.assertTrue(any('monitor' in item for item in issues))
        self.assertTrue(any('连续片段' in item for item in issues))

    def test_stale_catalog_document_still_resolves_from_saved_history(self):
        doc={'id':'old-document','country':'USA','category':'货币'}
        with patch('global_policy.latest',return_value={'sources':[]}),patch('global_policy.store.records',return_value=[{'payload':{'document':doc}}]):
            self.assertEqual(policy._find_document('old-document'),doc)

    def test_incompatible_comparison_rejected_before_web_and_paid_call(self):
        docs={'new':{'country':'USA','category':'货币'},'old':{'country':'JPN','category':'货币'}}
        with patch('global_policy._find_document',side_effect=lambda rid:docs[rid]),patch('global_policy._read_document') as web,patch('ai_client.structured_chat') as ai:
            with self.assertRaises(ValueError):policy.analyze('new','question','old')
            web.assert_not_called();ai.assert_not_called()

    def test_directory_types_are_not_all_assumed_to_be_industry_policy(self):
        self.assertEqual(policy.policy_kind({'category':'综合政策','title':'关于发展新质生产力的意见'}),'产业')
        self.assertEqual(policy.policy_kind({'category':'综合政策','title':'审计法实施条例'}),'待分类')

    def test_old_tracking_dates_and_unverified_currency_benefit_are_flagged(self):
        original={'claims':[{'research_direction':'出口企业自然对冲日元升值，可能受益',
            'monitor':'下次核验2026年10月1日数据','falsifier':'CPI低于1.5%'}]}
        warnings=policy.research_warnings(original,date(2026,10,14))
        self.assertEqual(len(warnings),3)
        self.assertIn('未经过独立历史校准',warnings[2])
        self.assertEqual(original['claims'][0]['falsifier'],'CPI低于1.5%')


if __name__=='__main__':unittest.main()
