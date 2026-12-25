import unittest

from ai_helpers import normalise_result
from utils import clean_one_line
from production import validate_launch_environment
from billing import get_plan_limit
from auth import authenticate_user, delete_account, register_user


class TestScoring(unittest.TestCase):
    def test_normalise_result_bounds_scores_and_calculates_total(self):
        questions = ["Question 1", "Question 2", "Question 3"]
        data = {
            "answers": [
                {"question": "Question 1", "score": 12, "summary": "Strong.", "missing": ["Detail"]},
                {"question": "Question 2", "score": -2, "summary": "Weak.", "missing": []},
                {"question": "Question 3", "score": 7, "summary": "Clear.", "missing": ["Example"]},
            ],
            "resume_fit_percent": 150,
            "missing_skills": ["Python", "SQL", "Communication"],
            "project_idea": "Build a small analytics dashboard.",
        }

        result = normalise_result(data, questions)

        self.assertEqual(result["answers"][0]["score"], 10)
        self.assertEqual(result["answers"][1]["score"], 0)
        self.assertEqual(result["resume_fit_percent"], 100)
        self.assertEqual(result["interview_score"], 57)

    def test_normalise_result_supplies_missing_answers(self):
        result = normalise_result({}, ["A", "B", "C"])
        self.assertEqual(len(result["answers"]), 3)
        self.assertTrue(all(answer["score"] == 0 for answer in result["answers"]))


class TestLaunchConfiguration(unittest.TestCase):
    def test_production_validation_catches_missing_secrets(self):
        import os

        previous = os.environ.copy()
        try:
            os.environ["APP_ENV"] = "production"
            for name in (
                "GROQ_API_KEY", "BEY_API_KEY", "AUTH_SECRET", "APP_BASE_URL",
                "DATABASE_URL", "SMTP_HOST", "SMTP_FROM", "STRIPE_PAYMENT_LINK",
            ):
                os.environ.pop(name, None)
            errors = validate_launch_environment()
            self.assertTrue(errors)
        finally:
            os.environ.clear()
            os.environ.update(previous)

    def test_paid_plan_limit(self):
        import os

        previous = os.environ.copy()
        try:
            os.environ["DAILY_INTERVIEW_LIMIT"] = "5"
            os.environ["PREMIUM_DAILY_LIMIT"] = "100"
            os.environ["DEFAULT_PAID_EMAILS"] = "premium@example.com"
            self.assertEqual(get_plan_limit("premium@example.com"), 100)
            self.assertEqual(get_plan_limit("free@example.com"), 5)
        finally:
            os.environ.clear()
            os.environ.update(previous)


class TestTextCleaning(unittest.TestCase):
    def test_clean_one_line_removes_whitespace_and_limits_length(self):
        cleaned = clean_one_line("  Senior\n  Python   Engineer  ", 12)
        self.assertEqual(cleaned, "Senior Pytho")


class TestAccountLifecycle(unittest.TestCase):
    def test_register_authenticate_and_delete_account(self):
        email = "test-account@example.com"
        try:
            delete_account(email)
        except Exception:
            pass
        registered = register_user("Test User", email, "secure-password", True)
        self.assertEqual(registered, email)
        self.assertEqual(authenticate_user(email.upper(), "secure-password"), email)
        self.assertIsNone(authenticate_user(email, "wrong-password"))
        with self.assertRaises(ValueError):
            register_user("Another Test", email, "another-password", False)
        with self.assertRaises(ValueError):
            register_user("Invalid User", "not-an-email", "secure-password", False)
        delete_account(email)
        self.assertIsNone(authenticate_user(email, "secure-password"))


if __name__ == "__main__":
    unittest.main()
