"""Tests for i18n formatting/translation and compliance workflows."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from jobpilot.apply.models import ApplicationStatus
from jobpilot.apply.tracker import ApplicationTracker
from jobpilot.compliance.service import ComplianceService, attribution_for
from jobpilot.i18n import format_currency, format_date, format_number, translate
from jobpilot.shared.models import ApplyType, Job
from jobpilot.users.store import UserStore


def make_job(source="adzuna") -> Job:
    return Job(
        source=source,
        source_job_id="1",
        title="Engineer",
        company="Globex",
        apply_url="https://x/1",
        apply_type=ApplyType.DEEPLINK,
    )


class TestI18n(unittest.TestCase):
    def test_translation_locales(self):
        self.assertEqual(translate("job.apply", "en"), "Apply")
        self.assertEqual(translate("job.apply", "es"), "Postular")
        self.assertEqual(translate("job.apply", "de"), "Bewerben")

    def test_translation_with_params(self):
        self.assertEqual(translate("match.score", "en", score=92), "92% match")

    def test_unknown_locale_falls_back_to_en(self):
        self.assertEqual(translate("job.save", "xx"), "Save")

    def test_unknown_key_returns_key(self):
        self.assertEqual(translate("nope.key", "en"), "nope.key")

    def test_number_formatting_per_locale(self):
        self.assertEqual(format_number(1234567, "en"), "1,234,567")
        self.assertEqual(format_number(1234567, "de"), "1.234.567")

    def test_currency_symbol_placement(self):
        self.assertEqual(format_currency(120000, "USD", "en"), "$120,000")
        self.assertEqual(format_currency(120000, "EUR", "de"), "120.000\u00a0€")

    def test_date_formatting(self):
        d = datetime(2026, 5, 31, tzinfo=timezone.utc)
        self.assertEqual(format_date(d, "en"), "2026-05-31")
        self.assertEqual(format_date(d, "de"), "31.05.2026")


class TestAttribution(unittest.TestCase):
    def test_known_source(self):
        attr = attribution_for(make_job("adzuna"))
        self.assertIn("Adzuna", attr["label"])
        self.assertEqual(attr["original"], "https://x/1")

    def test_unknown_source(self):
        attr = attribution_for(make_job("mystery"))
        self.assertIn("mystery", attr["label"])


class TestCompliance(unittest.TestCase):
    def setUp(self):
        self.store = UserStore()
        self.tracker = ApplicationTracker()
        self.svc = ComplianceService(self.store, self.tracker)

    def test_export_includes_applications(self):
        user = self.store.register("a@example.com", "password123")
        self.store.add_resume(user.id, "cv.txt", "Python engineer 5 years")
        self.tracker.create(user.id, make_job(), ApplicationStatus.APPLIED, tier=3)
        export = self.svc.export_user_data(user.id)
        self.assertEqual(export["user"]["email"], "a@example.com")
        self.assertEqual(len(export["applications"]), 1)

    def test_delete_removes_everything(self):
        user = self.store.register("a@example.com", "password123")
        self.tracker.create(user.id, make_job(), ApplicationStatus.APPLIED, tier=3)
        result = self.svc.delete_user_data(user.id)
        self.assertTrue(result["user_removed"])
        self.assertEqual(result["applications_removed"], 1)
        self.assertEqual(self.svc.export_user_data(user.id), {})
        self.assertEqual(self.tracker.list_for_user(user.id), [])


if __name__ == "__main__":
    unittest.main()
