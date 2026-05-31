"""Tests for accounts, sessions, resume parsing, and data deletion."""

from __future__ import annotations

import unittest

from jobpilot.users.resume import parse_resume
from jobpilot.users.security import hash_password, verify_password
from jobpilot.users.store import AuthError, UserStore


class TestSecurity(unittest.TestCase):
    def test_hash_and_verify(self):
        h = hash_password("correct horse")
        self.assertTrue(verify_password("correct horse", h))
        self.assertFalse(verify_password("wrong", h))

    def test_hash_is_salted(self):
        self.assertNotEqual(hash_password("same"), hash_password("same"))


class TestUserStore(unittest.TestCase):
    def setUp(self):
        self.store = UserStore()

    def test_register_and_login(self):
        user = self.store.register("a@example.com", "password123")
        token = self.store.authenticate("a@example.com", "password123")
        self.assertEqual(self.store.user_for_token(token).id, user.id)

    def test_duplicate_email_rejected(self):
        self.store.register("a@example.com", "password123")
        with self.assertRaises(AuthError):
            self.store.register("a@example.com", "password123")

    def test_weak_password_rejected(self):
        with self.assertRaises(AuthError):
            self.store.register("b@example.com", "short")

    def test_bad_login_raises(self):
        self.store.register("a@example.com", "password123")
        with self.assertRaises(AuthError):
            self.store.authenticate("a@example.com", "nope")

    def test_rate_limiting(self):
        self.store.register("a@example.com", "password123")
        for _ in range(5):
            with self.assertRaises(AuthError):
                self.store.authenticate("a@example.com", "wrong")
        # 6th attempt is rate-limited even with the correct password.
        with self.assertRaises(AuthError) as ctx:
            self.store.authenticate("a@example.com", "password123")
        self.assertIn("too many", str(ctx.exception))

    def test_per_user_scoping_of_resumes(self):
        u1 = self.store.register("a@example.com", "password123")
        u2 = self.store.register("b@example.com", "password123")
        self.store.add_resume(u1.id, "cv.txt", "Python engineer")
        self.assertEqual(len(self.store.list_resumes(u1.id)), 1)
        self.assertEqual(len(self.store.list_resumes(u2.id)), 0)

    def test_first_resume_is_default(self):
        u = self.store.register("a@example.com", "password123")
        r1 = self.store.add_resume(u.id, "cv1.txt", "Python")
        r2 = self.store.add_resume(u.id, "cv2.txt", "Java")
        self.assertTrue(r1.is_default)
        self.assertFalse(r2.is_default)
        self.store.set_default_resume(u.id, r2.id)
        self.assertEqual(self.store.default_resume(u.id).id, r2.id)

    def test_delete_user_removes_everything(self):
        u = self.store.register("a@example.com", "password123")
        token = self.store.authenticate("a@example.com", "password123")
        self.store.add_resume(u.id, "cv.txt", "Python")
        self.assertTrue(self.store.delete_user(u.id))
        self.assertIsNone(self.store.user_for_token(token))
        self.assertEqual(self.store.export_user(u.id), {})

    def test_export_user(self):
        u = self.store.register("a@example.com", "password123")
        self.store.add_resume(u.id, "cv.txt", "Senior Python engineer 6 years")
        export = self.store.export_user(u.id)
        self.assertEqual(export["user"]["email"], "a@example.com")
        self.assertEqual(len(export["resumes"]), 1)


class TestResumeParsing(unittest.TestCase):
    def test_extracts_skills_titles_years(self):
        text = (
            "Senior Software Engineer\n"
            "8 years of experience building systems.\n"
            "Skills: Python, FastAPI, PostgreSQL, AWS, Docker\n"
        )
        parsed = parse_resume(text)
        self.assertIn("python", parsed["skills"])
        self.assertIn("aws", parsed["skills"])
        self.assertEqual(parsed["years_experience"], 8.0)
        self.assertEqual(parsed["seniority"], "senior")
        self.assertTrue(any("Engineer" in t for t in parsed["titles"]))

    def test_infers_seniority_from_years_when_title_neutral(self):
        parsed = parse_resume("Developer with 3 years experience in Python")
        self.assertEqual(parsed["seniority"], "mid")


if __name__ == "__main__":
    unittest.main()
