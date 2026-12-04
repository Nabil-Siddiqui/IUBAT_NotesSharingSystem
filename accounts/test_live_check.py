from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from . import views
from .models import User


class RegistrationCheckTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("check_registration")

    def ask(self, kind, value):
        return self.client.get(self.url, {"kind": kind, "value": value})

    def message(self, kind, value):
        response = self.ask(kind, value)
        self.assertEqual(response.status_code, 200)
        return response.json()["message"]

    def test_a_free_student_id_has_no_message(self):
        self.assertEqual(self.message("student", "12345678"), "")

    def test_an_active_student_id_says_the_account_exists(self):
        User.objects.create_user(username="12345678", password="1234", full_name="A")
        self.assertIn("already exists", self.message("student", "12345678"))

    def test_an_unconfirmed_student_id_says_to_check_email(self):
        User.objects.create_user(
            username="12345678", password="1234", full_name="A", is_active=False
        )
        self.assertIn("check your email", self.message("student", "12345678"))

    def test_badly_formed_student_ids_are_not_reported(self):
        User.objects.create_user(username="12345678", password="1234", full_name="A")
        self.assertEqual(self.message("student", "1234"), "")
        self.assertEqual(self.message("student", "12345678a"), "")

    def test_faculty_emails_are_checked_ignoring_case_and_spaces(self):
        User.objects.create_user(
            username="rahman@iubat.edu", email="rahman@iubat.edu", password="1234",
            full_name="A", role=User.Role.FACULTY,
        )
        self.assertIn("already exists", self.message("faculty", "rahman@iubat.edu"))
        self.assertIn("already exists", self.message("faculty", "  Rahman@IUBAT.edu "))
        self.assertEqual(self.message("faculty", "other@iubat.edu"), "")
        self.assertEqual(self.message("faculty", "rahman@gmail.com"), "")

    def test_an_unknown_kind_gives_no_message(self):
        self.assertEqual(self.message("admin", "12345678"), "")

    def test_only_get_is_allowed(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)

    def test_too_many_checks_are_refused(self):
        for _ in range(views.CHECK_LIMIT):
            self.ask("student", "12345678")
        self.assertEqual(self.ask("student", "12345678").status_code, 429)

    def test_both_registration_pages_point_to_the_checker(self):
        for page in ("register", "register_faculty"):
            response = self.client.get(reverse(page))
            self.assertContains(response, f'data-check-url="{self.url}"')