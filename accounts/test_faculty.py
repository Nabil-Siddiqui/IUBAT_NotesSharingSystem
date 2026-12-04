from django.core import mail
from django.test import TestCase
from django.urls import reverse

from . import otp
from .models import Department, InterestArea, User
from .test_otp import latest_code


class FacultyModelRuleTests(TestCase):
    def test_faculty_name_part_cannot_be_8_digits(self):
        user = User(username="12345678@iubat.edu", email="12345678@iubat.edu",
                    role=User.Role.FACULTY, full_name="Test")
        with self.assertRaises(Exception):
            user.clean()

    def test_a_proper_faculty_address_passes(self):
        user = User(username="rahman@iubat.edu", email="rahman@iubat.edu",
                    role=User.Role.FACULTY, full_name="Test")
        user.clean()  # raises nothing

    def test_activating_a_faculty_member_makes_them_active_and_verified(self):
        user = User.objects.create_user(
            username="rahman@iubat.edu", email="rahman@iubat.edu", password="1234",
            full_name="Dr. Rahman", role=User.Role.FACULTY, is_active=False,
        )
        otp.activate_account(user)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_verified)


class FacultyRegistrationTests(TestCase):
    def setUp(self):
        self.department = Department.objects.create(name="CSE", code="03")
        self.networking = InterestArea.objects.create(name="Networking")
        self.programming = InterestArea.objects.create(name="Programming")
        self.url = reverse("register_faculty")
        self.confirm_url = reverse("confirm_email")

    def valid_data(self, **changes):
        data = {
            "username": "rahman@iubat.edu",
            "full_name": "Dr. Rahman",
            "department": self.department.id,
            "interests": [self.networking.id],
        }
        data.update(changes)
        return data

    def post(self, **changes):
        return self.client.post(self.url, self.valid_data(**changes))

    def assert_rejected(self, response, message):
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, message)
        self.assertEqual(User.objects.count(), 0)

    def test_page_loads_and_lists_the_interest_areas(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Networking")
        self.assertContains(response, "Programming")

    def test_password_is_not_asked_at_registration(self):
        response = self.client.get(self.url)
        self.assertNotContains(response, 'name="password1"')

    def test_valid_registration_creates_an_inactive_faculty_account(self):
        response = self.post()
        self.assertRedirects(response, self.confirm_url)
        user = User.objects.get(username="rahman@iubat.edu")
        self.assertEqual(user.role, User.Role.FACULTY)
        self.assertEqual(user.email, "rahman@iubat.edu")
        self.assertEqual(user.full_name, "Dr. Rahman")
        self.assertEqual(user.department, self.department)
        self.assertFalse(user.is_active)
        self.assertFalse(user.is_verified)
        self.assertFalse(user.has_usable_password())
        self.assertEqual(list(user.interests.all()), [self.networking])
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["rahman@iubat.edu"])

    def test_email_is_trimmed_and_lower_cased(self):
        self.post(username="  Rahman@IUBAT.edu ")
        self.assertTrue(User.objects.filter(username="rahman@iubat.edu").exists())

    def test_other_domains_are_rejected_with_one_clear_message(self):
        response = self.post(username="rahman@gmail.com")
        self.assert_rejected(response, "ending in @iubat.edu")
        self.assertNotContains(response, "Faculty must use an @iubat.edu email address.")

    def test_an_8_digit_address_is_rejected(self):
        response = self.post(username="12345678@iubat.edu")
        self.assert_rejected(response, "belongs to a student")

    def test_a_malformed_email_is_rejected(self):
        response = self.post(username="not-an-email")
        self.assert_rejected(response, "valid email")

    def test_at_least_one_interest_area_is_required(self):
        response = self.post(interests=[])
        self.assert_rejected(response, "at least one interest area")

    def test_several_interest_areas_can_be_chosen(self):
        self.post(interests=[self.networking.id, self.programming.id])
        user = User.objects.get(username="rahman@iubat.edu")
        self.assertEqual(user.interests.count(), 2)

    def test_an_unconfirmed_email_asks_the_faculty_member_to_check_their_email(self):
        self.post()
        response = self.post(full_name="Someone Else")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "check your email")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(User.objects.get(username="rahman@iubat.edu").full_name, "Dr. Rahman")

    def test_a_confirmed_email_cannot_be_registered_again(self):
        self.post()
        User.objects.filter(username="rahman@iubat.edu").update(is_active=True, is_verified=True)
        response = self.post(full_name="Someone Else")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")

    def test_whole_flow_ends_with_an_active_verified_faculty_account(self):
        self.post()
        response = self.client.post(self.confirm_url, {
            "identifier": "rahman@iubat.edu",
            "code": latest_code(),
            "password1": "1234",
            "password2": "1234",
            "action": "confirm",
        })
        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username="rahman@iubat.edu")
        self.assertEqual(user.role, User.Role.FACULTY)
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_verified)
        self.assertTrue(user.check_password("1234"))

    def test_the_confirm_page_ignores_capital_letters_in_the_email(self):
        self.post()
        self.client.post(self.confirm_url, {
            "identifier": "Rahman@IUBAT.EDU",
            "code": latest_code(),
            "password1": "1234",
            "password2": "1234",
            "action": "confirm",
        })
        self.assertTrue(User.objects.get(username="rahman@iubat.edu").is_active)

    def test_page_warns_when_no_interest_areas_exist(self):
        InterestArea.objects.all().delete()
        response = self.client.get(self.url)
        self.assertContains(response, "No interest areas have been set up yet")