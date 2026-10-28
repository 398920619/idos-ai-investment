import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sec_cashflow_evidence import inspect_filing, supplement

SOURCE='https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm'
STOCK={'sec_cik':320193,'sec_accession':'0000320193-25-000079','report_date':'2025-09-27',
       'period_start':'2024-09-29','financial_currency':'USD','ocf':100000000,
       'field_provenance':{},'cashflow_input_gaps':[{'field':k,'source':SOURCE,'period':'2025-09-27'}
           for k in ('interest_expense','finance_lease_additions')]}


def fact(name, value, context='annual', unit='usd', attrs=''):
    return f'<ix:nonFraction name="{name}" contextRef="{context}" unitRef="{unit}" scale="6" {attrs}>{value}</ix:nonFraction>'


def filing(extra='', context_extra=''):
    return ('''<html xmlns:us-gaap="http://fasb.org/us-gaap/2025"><body>
    <ix:nonNumeric name="dei:DocumentType">10-K</ix:nonNumeric>
    <xbrli:context id="annual"><xbrli:entity><xbrli:identifier>0000320193</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:startDate>2024-09-29</xbrli:startDate><xbrli:endDate>2025-09-27</xbrli:endDate></xbrli:period></xbrli:context>
    <xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>
    ''' + context_extra + fact('us-gaap:NetCashProvidedByUsedInOperatingActivities','100') + extra + '</body></html>').encode()


class OriginalCashflowTests(unittest.TestCase):
    def test_exact_annual_concepts_and_scales(self):
        raw=filing(fact('us-gaap:InterestExpense','2.5')+fact('us-gaap:RightOfUseAssetObtainedInExchangeForFinanceLeaseLiability','1'))
        out=inspect_filing(raw, STOCK, SOURCE)
        self.assertEqual(out['fields']['interest_expense']['value'],2500000)
        self.assertEqual(out['fields']['finance_lease_additions']['value'],1000000)
        self.assertEqual(len(out['content_hash']),64)

    def test_apple_lookalikes_and_unmatched_contexts_are_not_aliases(self):
        names=['aapl:RightofUseAssetsObtainedinExchangeforOperatingandFinanceLeaseLiabilities',
               'us-gaap:FinanceLeaseRightOfUseAsset','us-gaap:FinanceLeaseLiability',
               'us-gaap:OtherNonoperatingIncomeExpense','us-gaap:InterestIncomeExpenseNonoperatingNet',
               'us-gaap:InterestPaidNet','us-gaap:FinanceLeasePrincipalPayments']
        raw=filing(''.join(fact(n,'377') for n in names)+fact('us-gaap:InterestExpense','10','quarter')+
                   fact('us-gaap:InterestExpense','20',unit='eur'))
        out=inspect_filing(raw,STOCK,SOURCE)
        self.assertTrue(all(row['status']=='not_found' and 'value' not in row for row in out['fields'].values()))

    def test_dimensional_fact_and_wrong_company_are_excluded(self):
        for replacement in ('<xbrli:segment>business</xbrli:segment>',):
            context=filing().decode().split('<xbrli:context')[1].split('</xbrli:context>')[0]
            context='<xbrli:context'+context.replace('id="annual"','id="segment"').replace('</xbrli:entity>',replacement+'</xbrli:entity>')+'</xbrli:context>'
            out=inspect_filing(filing(fact('us-gaap:InterestExpense','10','segment'),context),STOCK,SOURCE)
            self.assertEqual(out['fields']['interest_expense']['status'],'not_found')
        with self.assertRaises(ValueError):inspect_filing(filing().replace(b'0000320193',b'0000789019'),STOCK,SOURCE)

    def test_original_identity_period_namespace_and_cashflow_must_match(self):
        cases=[({**STOCK,'ocf':99},SOURCE),({**STOCK,'report_date':'2024-09-28'},SOURCE),
               ({**STOCK,'period_start':'2025-06-29'},SOURCE),({**STOCK,'financial_currency':'EUR'},SOURCE),
               (STOCK,SOURCE.replace('000079','000078'))]
        for stock,source in cases:
            with self.subTest(stock=stock,source=source),self.assertRaises(ValueError):inspect_filing(filing(),stock,source)
        with self.assertRaises(ValueError):inspect_filing(filing().replace(b'fasb.org',b'example.com'),STOCK,SOURCE)

    def test_conflicting_invalid_and_nil_values_never_fill(self):
        out=inspect_filing(filing(fact('us-gaap:InterestExpense','1')+fact('us-gaap:InterestExpense','2')),STOCK,SOURCE)
        self.assertEqual(out['fields']['interest_expense']['status'],'conflict')
        for attrs in ('xsi:nil="true"','sign="-"','format="ixt:unknown"','continuedAt="next"'):
            out=inspect_filing(filing(fact('us-gaap:InterestExpense','1',attrs=attrs)),STOCK,SOURCE)
            self.assertNotIn('value',out['fields']['interest_expense'])

    def test_explicit_reported_zero_is_distinct_from_missing(self):
        out=inspect_filing(filing(fact('us-gaap:InterestExpense','—',attrs='format="ixt:zerodash"')),STOCK,SOURCE)
        self.assertEqual(out['fields']['interest_expense']['value'],0)
        self.assertNotIn('value',out['fields']['finance_lease_additions'])

    def test_supplement_preserves_original_and_existing_values_with_provenance(self):
        stock=copy.deepcopy(STOCK);stock['finance_lease_additions']=5000000
        before=copy.deepcopy(stock)
        submission={'filings':{'recent':{'accessionNumber':[stock['sec_accession']],
                    'primaryDocument':['aapl-20250927.htm'],'form':['10-K']}}}
        raw=filing(fact('us-gaap:InterestExpense','2.5')+fact('us-gaap:RightOfUseAssetObtainedInExchangeForFinanceLeaseLiability','1'))
        with patch('us_disclosures.download',return_value=submission),patch('sec_cashflow_evidence.read_original',return_value=(raw,1234)):
            out=supplement(stock)
        self.assertEqual(stock,before)
        self.assertEqual(out['interest_expense'],2500000)
        self.assertEqual(out['finance_lease_additions'],5000000)
        self.assertEqual(out['field_provenance']['interest_expense']['source'],SOURCE)
        self.assertEqual(out['cashflow_source_audit']['fetched_at_unix'],1234)

    def test_network_failure_is_not_reported_as_missing_disclosure(self):
        with patch('us_disclosures.download',side_effect=OSError):out=supplement(copy.deepcopy(STOCK))
        self.assertEqual(out['cashflow_source_audit']['status'],'unavailable')
        self.assertTrue(all('original_checked' not in g for g in out['cashflow_input_gaps']))
        self.assertNotIn('interest_expense',out)

    def test_successful_check_without_amounts_keeps_gap(self):
        submission={'filings':{'recent':{'accessionNumber':[STOCK['sec_accession']],
                    'primaryDocument':['aapl-20250927.htm'],'form':['10-K']}}}
        with patch('us_disclosures.download',return_value=submission),patch('sec_cashflow_evidence.read_original',return_value=(filing(),1234)):
            out=supplement(copy.deepcopy(STOCK))
        self.assertTrue(all(g['original_checked'] for g in out['cashflow_input_gaps']))
        self.assertNotIn('interest_expense',out)
        self.assertNotIn('finance_lease_additions',out)

if __name__=='__main__':unittest.main()
