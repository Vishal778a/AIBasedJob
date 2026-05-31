"""In-memory user store with sessions and per-user data scoping.

Implements account creation, password auth with rate limiting (Requirement
9.3), session tokens, profile and resume management scoped to the owning user
(Requirement 9.4), and full data deletion (Requirement 3.6 / 10.4).

This is the MVP stand-in for the Auth/Profile service backed by Postgres.
"""

from __future__ import annotations

import time

from jobpilot.users.models import Profile, Resume, User
from jobpilot.users.resume import parse_resume
from jobpilot.users.security import hash_password, new_token, verify_password


class AuthError(Exception):
    """Raised for registration/login failures."""


_MAX_FAILED = 5
_LOCKOUT_WINDOW_SECONDS = 300


class UserStore:
    def __init__(self) -> None:
        self._users: dict[str, User] = {}
        self._email_index: dict[str, str] = {}
        self._profiles: dict[str, Profile] = {}
        self._resumes: dict[str, dict[str, Resume]] = {}
        self._sessions: dict[str, str] = {}  # token -> user_id
        self._failed: dict[str, list[float]] = {}  # email -> failure timestamps
        self._seq = 0

    def _next_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}_{self._seq}"

    # --- accounts -----------------------------------------------------------
    def register(self, email: str, password: str, locale: str = "en") -> User:
        email = email.strip().lower()
        if not email or "@" not in email:
            raise AuthError("invalid email")
        if email in self._email_index:
            raise AuthError("email already registered")
        if len(password) < 8:
            raise AuthError("password must be at least 8 characters")
        user = User(
            id=self._next_id("user"),
            email=email,
            password_hash=hash_password(password),
            locale=locale,
        )
        self._users[user.id] = user
        self._email_index[email] = user.id
        self._profiles[user.id] = Profile(user_id=user.id, locale=locale)
        self._resumes[user.id] = {}
        return user

    def _rate_limited(self, email: str) -> bool:
        now = time.time()
        attempts = [
            t for t in self._failed.get(email, []) if now - t < _LOCKOUT_WINDOW_SECONDS
        ]
        self._failed[email] = attempts
        return len(attempts) >= _MAX_FAILED

    def authenticate(self, email: str, password: str) -> str:
        """Return a new session token on success; raise AuthError otherwise."""
        email = email.strip().lower()
        if self._rate_limited(email):
            raise AuthError("too many attempts, try again later")
        user_id = self._email_index.get(email)
        user = self._users.get(user_id) if user_id else None
        if user is None or not verify_password(password, user.password_hash):
            self._failed.setdefault(email, []).append(time.time())
            raise AuthError("invalid credentials")
        self._failed[email] = []
        token = new_token()
        self._sessions[token] = user.id
        return token

    def user_for_token(self, token: str | None) -> User | None:
        if not token:
            return None
        user_id = self._sessions.get(token)
        return self._users.get(user_id) if user_id else None

    def logout(self, token: str) -> None:
        self._sessions.pop(token, None)

    # --- profiles -----------------------------------------------------------
    def get_profile(self, user_id: str) -> Profile | None:
        return self._profiles.get(user_id)

    def save_profile(self, profile: Profile) -> Profile:
        if profile.user_id not in self._users:
            raise AuthError("unknown user")
        self._profiles[profile.user_id] = profile
        return profile

    # --- resumes ------------------------------------------------------------
    def add_resume(self, user_id: str, filename: str, text: str) -> Resume:
        if user_id not in self._users:
            raise AuthError("unknown user")
        parsed = parse_resume(text)
        resumes = self._resumes.setdefault(user_id, {})
        resume = Resume(
            id=self._next_id("resume"),
            user_id=user_id,
            filename=filename,
            raw_text=text,
            parsed=parsed,
            is_default=len(resumes) == 0,  # first resume is default
        )
        resumes[resume.id] = resume
        return resume

    def list_resumes(self, user_id: str) -> list[Resume]:
        return list(self._resumes.get(user_id, {}).values())

    def set_default_resume(self, user_id: str, resume_id: str) -> None:
        resumes = self._resumes.get(user_id, {})
        if resume_id not in resumes:
            raise AuthError("unknown resume")
        for rid, resume in resumes.items():
            resume.is_default = rid == resume_id

    def default_resume(self, user_id: str) -> Resume | None:
        for resume in self._resumes.get(user_id, {}).values():
            if resume.is_default:
                return resume
        return None

    # --- compliance ---------------------------------------------------------
    def delete_user(self, user_id: str) -> bool:
        """Remove a user and all associated data (Requirement 3.6 / 10.4)."""
        user = self._users.pop(user_id, None)
        if user is None:
            return False
        self._email_index.pop(user.email, None)
        self._profiles.pop(user_id, None)
        self._resumes.pop(user_id, None)
        self._failed.pop(user.email, None)
        for token in [t for t, uid in self._sessions.items() if uid == user_id]:
            self._sessions.pop(token, None)
        return True

    def export_user(self, user_id: str) -> dict:
        """Export all data for a user (Requirement 10.4)."""
        user = self._users.get(user_id)
        if user is None:
            return {}
        profile = self._profiles.get(user_id)
        return {
            "user": user.public_dict(),
            "profile": profile.to_dict() if profile else None,
            "resumes": [r.to_dict() for r in self.list_resumes(user_id)],
        }
