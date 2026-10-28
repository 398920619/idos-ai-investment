import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import tencent_umg_registration as reg
import tencent_investment_lookthrough as look


class RegistrationTests(unittest.TestCase):
    def test_archived_shares_exclude_agreement_votes_and_never_unlock_valuation(self):
        r = reg.audit(2025, '2026-04-09')
        self.assertEqual(r['status'], 'archived_notification_only')
        self.assertEqual([x['shares'] for x in r['rows']], [173483443, 36031379, 0])
        self.assertEqual(r['registered_shares'], 209514822)
        self.assertEqual(r['registered_votes'], 730051563)
        for key in ('actual_year_end_parent_percent', 'tax_basis', 'noncontrolling_value'):
            self.assertIsNone(r[key])
        self.assertFalse(r['ready_for_valuation'])
        self.assertIn('20250525042727', r['source'])

    def test_archive_time_is_not_transaction_time_or_first_publication(self):
        for cutoff in ('2025-05-20', '2025-05-21', '2025-05-24'):
            r = reg.audit(2025, cutoff)
            self.assertEqual(r['status'], 'unavailable')
            self.assertEqual(r['rows'], [])
            self.assertIsNone(r['registered_shares'])
        self.assertEqual(reg.audit(2025, '2025-05-25')['status'], 'archived_notification_only')

    def test_no_cross_year_or_malformed_vintage(self):
        for year in (2024, 2026, True, '2025', None):
            self.assertEqual(reg.audit(year, '2026-04-09')['rows'], [])
        for cutoff in ('invalid', None, 20260409):
            self.assertEqual(reg.audit(2025, cutoff)['rows'], [])

    def test_missing_or_tampered_capture_is_local_to_registration(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / 'capture.txt'
            for contents in (None, 'modified archive content'):
                if contents is not None:
                    p.write_text(contents)
                with patch.object(reg, 'CAPTURE_PATH', p), patch.object(look, 'verified_document', return_value=True):
                    r = look.audit({'year': 2025, 'published_at': '2026-04-09'})['rows'][0]
                self.assertEqual(r['registered_capital_percent'], 11.45)
                self.assertEqual(r['registration_review']['rows'], [])
                self.assertEqual(r['reverse_holding_review']['interest_percent'], .8)

    def test_tampered_counts_are_rejected_not_displayed(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / 'ledger.json'
            p.write_bytes(reg.LEDGER_PATH.read_bytes().replace(b'173483443', b'173483444'))
            with patch.object(reg, 'LEDGER_PATH', p):
                self.assertEqual(reg.audit(2025, '2026-04-09')['rows'], [])

    def test_2024_has_no_2025_registration_attached(self):
        with patch.object(look, 'verified_document', return_value=True):
            r = look.audit({'year': 2024, 'published_at': '2025-04-08'})['rows'][0]
        self.assertNotIn('registration_review', r)
