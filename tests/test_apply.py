"""Tests for the apply engine: signing, field mapping, tier routing, tracker."""

from __future__ import annotations

import unittest

from jobpilot.apply.field_mapping import map_profile_to_fields
from jobpilot.apply.models import ApplicationStatus
from jobpilot.apply.service import ApplyService
from jobpilot.apply.signing import sign_payload, verify_payload
from jobpilot.apply.tracker import ApplicationTracker
from jobpilot.shared.models import ApplyType, Job, Seniority
from jobpilot.users.models import Profile


def make_job(apply_type=ApplyType.ATS, **overrides) -> Job:
    base = dict(
        source="greenhouse",
        source_job_id="1",
        title="Senior Python Engineer",
        company="Globex",
        apply_url="https://x/1",
        apply_type=apply_type,
        ats_provider="greenhouse" if apply_type is ApplyType.ATS else None,
        skills=["python", "fastapi"],
        seniority=Seniority.SENIOR,
    )
    base.update(overrides)
    return Job(**base)


def make_profile() -> Profile:
    return Profile(
        user_id="u1",
        headline="Senior Python Engineer",
        skills=["python", "fastapi"],
        titles=["Senior Python Engineer"],
        years_experience=7,
        preferred_locations=["London"],
    )


class TestSigning(unittest.TestCase):
    def test_roundtrip(self):
        token = sign_payload({"fields": {"email": "a@b.com"}}, "secret")
        body = verify_payload(token, "secret")
        self.assertIsNotNone(body)
        self.assertEqual(body["fields"]["email"], "a@b.com")

    def test_tampering_detected(self):
        token = sign_payload({"x": 1}, "secret")
        tampered = token[:-2] + ("aa" if not token.endswith("aa") else "bb")
        self.assertIsNone(verify_payload(tampered, "secret"))

    def test_wrong_secret(self):
        token = sign_payload({"x": 1}, "secret")
        self.assertIsNone(verify_payload(token, "other"))

    def test_expiry(self):
        token = sign_payload({"x": 1}, "secret", ttl_seconds=10)
        self.assertIsNone(verify_payload(token, "secret", now=10**12))


class TestFieldMapping(unittest.TestCase):
    def test_maps_known_synonyms(self):
        mapped, unmapped = map_profile_to_fields(
            make_profile(),
            ["Email", "current_location", "key_skills", "nickname"],
            email="a@b.com",
        )
        self.assertEqual(mapped["Email"], "a@b.com")
        self.assertEqual(mapped["current_location"], "London")
        self.assertIn("python", mapped["key_skills"])
        self.assertIn("nickname", unmapped)

    def test_splits_full_name(self):
        mapped, _ = map_profile_to_fields(
            make_profile(), ["first_name", "last_name"], full_name="Ada Lovelace"
        )
        self.assertEqual(mapped["first_name"], "Ada")
        self.assertEqual(mapped["last_name"], "Lovelace")


class TestApplyEngine(unittest.TestCase):
    def setUp(self):
        self.tracker = ApplicationTracker()
        self.svc = ApplyService(tracker=self.tracker)
        self.profile = make_profile()

    def test_requires_confirmation(self):
        outcome = self.svc.apply("u1", make_job(), self.profile, confirm=False)
        self.assertEqual(outcome.status, "needs_confirmation")
        self.assertIsNone(outcome.application)

    def test_tier1_native_submit(self):
        outcome = self.svc.apply(
            "u1",
            make_job(),
            self.profile,
            confirm=True,
            email="a@b.com",
            full_name="Ada Lovelace",
        )
        self.assertEqual(outcome.tier, 1)
        self.assertEqual(outcome.status, "submitted")
        self.assertEqual(outcome.application.status, ApplicationStatus.APPLIED)

    def test_tier1_failure_preserves_draft(self):
        def boom(_job, _fields):
            raise RuntimeError("captcha required")

        svc = ApplyService(tracker=self.tracker, submit_fn=boom)
        outcome = svc.apply("u1", make_job(), self.profile, confirm=True)
        self.assertEqual(outcome.status, "draft_saved")
        self.assertEqual(outcome.application.status, ApplicationStatus.DRAFT)
        self.assertIn("captcha", outcome.error)

    def test_tier2_external_autofill_token(self):
        job = make_job(apply_type=ApplyType.EXTERNAL, ats_provider=None)
        outcome = self.svc.apply("u1", job, self.profile, confirm=True, email="a@b.com")
        self.assertEqual(outcome.tier, 2)
        self.assertIsNotNone(outcome.autofill_token)
        body = verify_payload(outcome.autofill_token, self.svc.signing_secret)
        self.assertEqual(body["fields"]["email"], "a@b.com")

    def test_tier3_deeplink(self):
        job = make_job(apply_type=ApplyType.DEEPLINK, ats_provider=None)
        outcome = self.svc.apply("u1", job, self.profile, confirm=True)
        self.assertEqual(outcome.tier, 3)
        self.assertEqual(outcome.apply_url, "https://x/1")

    def test_save_job_is_idempotent(self):
        job = make_job()
        self.svc.save_job("u1", job)
        again = self.svc.save_job("u1", job)
        self.assertEqual(again.status, "already_tracked")


class TestTracker(unittest.TestCase):
    def setUp(self):
        self.tracker = ApplicationTracker()

    def test_status_history_and_dashboard(self):
        app = self.tracker.create("u1", make_job(), ApplicationStatus.APPLIED, tier=1)
        self.tracker.update_status(app.id, ApplicationStatus.INTERVIEWING, "phone screen")
        self.tracker.update_status(app.id, ApplicationStatus.OFFER, "verbal offer")
        refreshed = self.tracker.get(app.id)
        self.assertEqual(refreshed.status, ApplicationStatus.OFFER)
        self.assertEqual(len(refreshed.events), 3)  # applied + interviewing + offer
        dash = self.tracker.dashboard("u1")
        self.assertEqual(dash["offer"], 1)
        self.assertEqual(dash["total"], 1)

    def test_notes(self):
        app = self.tracker.create("u1", make_job(), ApplicationStatus.SAVED, tier=1)
        self.tracker.add_note(app.id, "referred by a friend")
        self.assertIn("referred", self.tracker.get(app.id).events[-1].note)


if __name__ == "__main__":
    unittest.main()
