import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[2])]
import research_dossier as dossier
from strategy_research import source_cards,refresh_material_index
from research_claims import continuous_quote


def fixture(item):
    marker=' '.join(item['required_text'])
    body=marker+' '+('The original publication describes the scope of consumer demand and risks. '*10)
    if item['provider']=='Circana':
        return ('<nav>UNRELATED NAVIGATION</nav><div data-hook="post-description">'+body+'</div><footer>UNRELATED FOOTER</footer>').encode()
    return ('<main id="content">'+body+'</main><aside>UNRELATED RECALL</aside>').encode()


class PopmartPrimaryEvidenceTests(unittest.TestCase):
    def test_three_primary_sources_have_observation_period_separate_from_publication(self):
        a,b,c=dossier.POPMART_PRIMARY_2025
        self.assertEqual((a['published_at'],b['published_at']),('2026-01-27','2026-02-03'))
        self.assertEqual(a['observation_period'],b['observation_period'])
        self.assertTrue(a['observation_period'].startswith('2025'))
        self.assertEqual(c['observation_period'],'2025-08-18')
        self.assertIn('仿冒',c['research_scope'])
        self.assertIn('不能',a['research_scope'])

    def test_extracts_verified_article_instead_of_navigation_or_related_recalls(self):
        for item in dossier.POPMART_PRIMARY_2025:
            text=dossier.primary_article(fixture(item),item)
            self.assertNotIn('UNRELATED',text)
            for marker in item['required_text']:self.assertIn(marker,text)

    def test_missing_article_or_wrong_date_never_becomes_evidence(self):
        item=dossier.POPMART_PRIMARY_2025[0]
        for raw in [b'<nav>Only a title</nav>',fixture(item).replace(b'January 27, 2026',b'January 27, 2024')]:
            with self.assertRaises(ValueError):dossier.primary_article(raw,item)

    def test_other_companies_do_not_gain_new_requests(self):
        with patch.object(dossier.web_research,'retrieve') as fetch:
            self.assertEqual(dossier.collect_comparisons({'code':'00700'}),{'documents':[],'failures':[]})
            fetch.assert_not_called()

    def test_primary_source_failure_preserves_the_other_two_and_does_not_invent_text(self):
        items=copy.deepcopy(dossier.POPMART_PRIMARY_2025)
        def fetch(url,**kwargs):
            item=next(x for x in items if x['url']==url)
            if item is items[-1]:raise ValueError('网页服务返回状态 403')
            return url,'text/html',fixture(item)
        with tempfile.TemporaryDirectory() as folder,patch.object(dossier,'CACHE',Path(folder)),patch.object(dossier,'POPMART_SOURCES',[]),patch.object(dossier.web_research,'retrieve',side_effect=fetch):
            result=dossier.collect_comparisons({'code':'09992'})
        self.assertEqual(len(result['documents']),2)
        self.assertEqual(len(result['failures']),1)
        self.assertTrue(all(x['observation_period'].startswith('2025') for x in result['documents']))

    def test_focus_requires_exact_source_metadata_and_does_not_accept_user_hints(self):
        item=dossier.POPMART_PRIMARY_2025[0]
        self.assertTrue(dossier.retrieval_terms(item))
        self.assertEqual(dossier.retrieval_terms({**item,'published_at':'2024-01-01'}),{})
        self.assertEqual(dossier.retrieval_terms({**item,'url':'https://example.com/fake','retrieval_terms':{'S':['anything']}}),{})
        self.assertEqual(dossier.retrieval_terms({**item,'metadata_only':True}),{})

    def test_registry_hints_select_only_literal_2025_material_without_relaxing_citations(self):
        item=dossier.POPMART_PRIMARY_2025[0]
        doc={**item,'id':'g12','text':dossier.primary_article(fixture(item),item),'content_hash':'test-no-page-archive'}
        cards=source_cards([doc],('O',))
        self.assertTrue(cards)
        self.assertTrue(any('Collectibles grew' in c['quote'] for c in cards))
        self.assertTrue(all(continuous_quote(c['quote'],[doc]) and len(c['quote'])<=700 for c in cards))
        self.assertTrue(all(c['observation_period'].startswith('2025') for c in cards))

    def test_unrelated_sources_retain_previous_card_shape(self):
        doc={'id':'other','text':'The demand for collectibles is rising. '*25,'url':'https://example.com/original','content_hash':'test-no-page-archive'}
        cards=source_cards([doc],('O',))
        self.assertTrue(cards)
        self.assertTrue(all('retrieval_terms' not in c and 'observation_period' not in c for c in cards))

    def test_repaired_material_index_lists_new_sources_without_changing_claims_or_financials(self):
        item=dossier.POPMART_PRIMARY_2025[0]
        doc={**item,'id':'new-primary','text':dossier.primary_article(fixture(item),item),'content_hash':'original-text-hash'}
        report={'snapshot':{'stock':{'fcf':None,'shares':123}},'valuation':{'models':[{'model':'DCF','value':None}]},
                'sections':[{'title':'SWOT 与 TOWS','evidence':[{'claim':'已冻结观点'}]}],
                'quality_gate':{'status':'incomplete'},'collection':{'documents':[doc]},
                'source_coverage':{'items':[]},'evidence_cards':[]}
        original=copy.deepcopy(report)
        refresh_material_index(report)
        for key in ('snapshot','valuation','sections','quality_gate','collection'):
            self.assertEqual(report[key],original[key])
        self.assertEqual(report['source_coverage']['items'][0]['source'],item['url'])
        self.assertEqual(report['evidence_cards'][0]['provider'],'Circana')
        self.assertEqual(report['evidence_cards'][0]['published_at'],'2026-01-27')


if __name__=='__main__':unittest.main()
