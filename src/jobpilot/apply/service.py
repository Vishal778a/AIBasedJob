"""The tiered apply engine (Requirement 6).

Routes an apply request to the correct handler based on the job's ``apply_type``:

- Tier 1 (ATS): map the profile to the ATS form and submit on the user's behalf
  after explicit confirmation; on failure, preserve a DRAFT and surface a clear,
  retryable error (6.5).
- Tier 2 (external): produce a signed, short-lived autofill payload for the
  browser extension; the user performs the final submit (6.2, 6.4).
- Tier 3 (deep-link): return the original posting URL for manual apply (6.3).

No application is ever submitted without explicit confirmation (6.4), and every
application records the tier and assets used (6.6).
"""

from __future__ import annotations

from collections.abc import Callable

from jobpilot.apply.field_mapping import map_profile_to_fields
from jobpilot.apply.models import ApplicationStatus, ApplyOutcome
from jobpilot.apply.signing import sign_payload
from jobpilot.apply.tracker import ApplicationTracker
from jobpilot.shared.models import ApplyType, Job
from jobpilot.users.models import Profile

# A submit function takes (job, mapped_fields) and returns nothing on success,
# raising on failure. The default simulates a successful ATS submission.
SubmitFn = Callable[[Job, dict], None]


def _default_submit(_job: Job, _fields: dict) -> None:
    return None


class ApplyService:
    def __init__(
        self,
        tracker: ApplicationTracker | None = None,
        submit_fn: SubmitFn | None = None,
        signing_secret: str = "dev-secret-change-me",  # noqa: S107 (dev default; override in prod)
    ) -> None:
        self.tracker = tracker or ApplicationTracker()
        self.submit_fn = submit_fn or _default_submit
        self.signing_secret = signing_secret

    def save_job(self, user_id: str, job: Job) -> ApplyOutcome:
        """Save a job to the pipeline without applying (status SAVED)."""
        existing = self.tracker.find_by_job(user_id, job.hash)
        if existing:
            return ApplyOutcome(
                tier=job.apply_type.tier,
                status="already_tracked",
                application=existing,
                message="Job is already in your pipeline.",
            )
        app = self.tracker.create(
            user_id, job, ApplicationStatus.SAVED, job.apply_type.tier
        )
        return ApplyOutcome(
            tier=app.tier, status="saved", application=app, message="Job saved."
        )

    def apply(
        self,
        user_id: str,
        job: Job,
        profile: Profile,
        *,
        confirm: bool,
        resume_id: str | None = None,
        cover_letter: str | None = None,
        form_fields: list[str] | None = None,
        full_name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        resume_text: str | None = None,
        linkedin: str | None = None,
    ) -> ApplyOutcome:
        tier = job.apply_type.tier

        # Requirement 6.4: never submit without explicit confirmation.
        if not confirm:
            return ApplyOutcome(
                tier=tier,
                status="needs_confirmation",
                message="Confirm to submit this application.",
            )

        if job.apply_type is ApplyType.ATS:
            return self._apply_ats(
                user_id,
                job,
                profile,
                resume_id=resume_id,
                cover_letter=cover_letter,
                form_fields=form_fields,
                full_name=full_name,
                email=email,
                phone=phone,
                resume_text=resume_text,
                linkedin=linkedin,
            )
        if job.apply_type is ApplyType.EXTERNAL:
            return self._apply_external(
                user_id,
                job,
                profile,
                resume_id=resume_id,
                cover_letter=cover_letter,
                form_fields=form_fields,
                full_name=full_name,
                email=email,
                phone=phone,
                resume_text=resume_text,
                linkedin=linkedin,
            )
        return self._apply_deeplink(
            user_id, job, resume_id=resume_id, cover_letter=cover_letter
        )

    # --- tier handlers ------------------------------------------------------
    def _apply_ats(
        self,
        user_id,
        job,
        profile,
        *,
        resume_id,
        cover_letter,
        form_fields,
        full_name,
        email,
        phone,
        resume_text,
        linkedin,
    ):
        fields = form_fields or ["full_name", "email", "resume", "cover_letter"]
        mapped, unmapped = map_profile_to_fields(
            profile,
            fields,
            full_name=full_name,
            email=email,
            phone=phone,
            resume_text=resume_text,
            cover_letter=cover_letter,
            linkedin=linkedin,
        )
        try:
            self.submit_fn(job, mapped)
        except Exception as exc:  # preserve a draft on failure (Req 6.5)
            app = self.tracker.create(
                user_id,
                job,
                ApplicationStatus.DRAFT,
                tier=1,
                resume_id=resume_id,
                cover_letter=cover_letter,
                note=f"Submission failed: {exc}",
            )
            return ApplyOutcome(
                tier=1,
                status="draft_saved",
                application=app,
                error=str(exc),
                message="Submission failed; your draft was saved. You can retry.",
            )
        app = self.tracker.create(
            user_id,
            job,
            ApplicationStatus.APPLIED,
            tier=1,
            resume_id=resume_id,
            cover_letter=cover_letter,
            note=f"Submitted natively via {job.ats_provider or 'ATS'} "
            f"({len(mapped)} fields mapped, {len(unmapped)} unmapped).",
        )
        return ApplyOutcome(
            tier=1,
            status="submitted",
            application=app,
            message="Application submitted natively.",
        )

    def _apply_external(
        self,
        user_id,
        job,
        profile,
        *,
        resume_id,
        cover_letter,
        form_fields,
        full_name,
        email,
        phone,
        resume_text,
        linkedin,
    ):
        fields = form_fields or ["full_name", "email", "resume", "cover_letter"]
        mapped, unmapped = map_profile_to_fields(
            profile,
            fields,
            full_name=full_name,
            email=email,
            phone=phone,
            resume_text=resume_text,
            cover_letter=cover_letter,
            linkedin=linkedin,
        )
        token = sign_payload(
            {"job_hash": job.hash, "apply_url": job.apply_url, "fields": mapped},
            self.signing_secret,
        )
        app = self.tracker.create(
            user_id,
            job,
            ApplicationStatus.APPLIED,
            tier=2,
            resume_id=resume_id,
            cover_letter=cover_letter,
            note=f"Assisted autofill prepared ({len(mapped)} fields, "
            f"{len(unmapped)} to complete manually).",
        )
        return ApplyOutcome(
            tier=2,
            status="autofill_ready",
            application=app,
            autofill_token=token,
            apply_url=job.apply_url,
            message="Autofill payload ready; complete the submit in the extension.",
        )

    def _apply_deeplink(self, user_id, job, *, resume_id, cover_letter):
        app = self.tracker.create(
            user_id,
            job,
            ApplicationStatus.APPLIED,
            tier=3,
            resume_id=resume_id,
            cover_letter=cover_letter,
            note="Deep-linked to the original posting; marked applied by user.",
        )
        return ApplyOutcome(
            tier=3,
            status="deeplink",
            application=app,
            apply_url=job.apply_url,
            message="Opened the original posting; tracked as applied.",
        )
