import re
import time
from datetime import timedelta

from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from . import otp
from .models import Department, EmailOTP, User
from .views import SETUP_KEY


def latest_code():
    """Read the 6-digit code out of the newest email."""
    return re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)


def wrong_version_of(code):
    return "000000" if code != "000000" else "111111"


def make_student(username="12345678"):
    return User.objects.create_user(
        username=username, password="1234",
        full_name="Test Student", is_active=False,
    )


class OtpFunctionTests(TestCase):
    def setUp(self):
        self.user = make_student()

    def test_code_is_emailed_to_the_university_address(self):
        otp.send_code(self.user)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["12345678@iubat.edu"])

    def test_code_is_stored_hashed(self):
        otp.send_code(self.user)
        self.assertNotEqual(EmailOTP.objects.get().code_hash, latest_code())

    def test_correct_code_is_accepted(self):
        otp.send_code(self.user)
        self.assertEqual(otp.check_code(self.user, latest_code()), "ok")

    def test_wrong_code_is_rejected(self):
        otp.send_code(self.user)
        bad = wrong_version_of(latest_code())
        self.assertEqual(otp.check_code(self.user, bad), "wrong")

    def test_code_works_only_once(self):
        otp.send_code(self.user)
        code = latest_code()
        self.assertEqual(otp.check_code(self.user, code), "ok")
        self.assertEqual(otp.check_code(self.user, code), "none")

    def test_expired_code_is_rejected(self):
        otp.send_code(self.user)
        EmailOTP.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(otp.check_code(self.user, latest_code()), "expired")

    def test_five_wrong_attempts_lock_the_code(self):
        otp.send_code(self.user)
        code = latest_code()
        bad = wrong_version_of(code)
        for _ in range(otp.MAX_ATTEMPTS - 1):
            self.assertEqual(otp.check_code(self.user, bad), "wrong")
        self.assertEqual(otp.check_code(self.user, bad), "locked")
        self.assertEqual(otp.check_code(self.user, code), "locked")

    def test_a_new_code_replaces_the_old_one(self):
        otp.send_code(self.user)
        otp.send_code(self.user)
        self.assertEqual(self.user.email_codes.filter(is_used=False).count(), 1)

    def test_resend_cooldown(self):
        self.assertEqual(otp.seconds_until_resend(self.user), 0)
        otp.send_code(self.user)
        self.assertGreater(otp.seconds_until_resend(self.user), 0)
        EmailOTP.objects.update(created_at=timezone.now() - timedelta(seconds=61))
        self.assertEqual(otp.seconds_until_resend(self.user), 0)

    def test_activating_a_student_makes_them_active_and_verified(self):
        otp.activate_account(self.user)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
        self.assertTrue(self.user.is_verified)


class ConfirmEmailViewTests(TestCase):
    def setUp(self):
        self.department = Department.objects.create(name="CSE", code="03")
        self.confirm_url = reverse("confirm_email")
        self.password_url = reverse("choose_password")

    def register(self, **changes):
        data = {
            "username": "12345678",
            "full_name": "Test Student",
            "department": self.department.id,
        }
        data.update(changes)
        return self.client.post(reverse("register"), data)

    def confirm(self, client=None, **data):
        payload = {"student_id": "12345678", "code": "", "action": "confirm"}
        payload.update(data)
        return (client or self.client).post(self.confirm_url, payload)

    def choose_password(self, client=None, password1="1234", password2=None):
        payload = {
            "password1": password1,
            "password2": password1 if password2 is None else password2,
        }
        return (client or self.client).post(self.password_url, payload)

    def test_registering_sends_a_code_and_opens_the_confirm_page(self):
        response = self.register()
        self.assertRedirects(response, self.confirm_url)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["12345678@iubat.edu"])

    def test_confirm_page_opens_without_a_registration(self):
        response = self.client.get(self.confirm_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Confirm your email")

    def test_correct_code_leads_to_the_password_page(self):
        self.register()
        response = self.confirm(code=latest_code())
        self.assertRedirects(response, self.password_url)
        self.assertFalse(User.objects.get(username="12345678").is_active)

    def test_choosing_a_password_activates_the_account(self):
        self.register()
        self.confirm(code=latest_code())
        response = self.choose_password(password1="1234")
        self.assertRedirects(response, reverse("home"))
        user = User.objects.get(username="12345678")
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_verified)
        self.assertTrue(user.check_password("1234"))

    def test_the_two_passwords_must_match(self):
        self.register()
        self.confirm(code=latest_code())
        response = self.choose_password(password1="1234", password2="4321")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "do not match")
        self.assertFalse(User.objects.get(username="12345678").is_active)

    def test_password_page_needs_a_confirmed_code(self):
        self.register()
        response = self.client.get(self.password_url)
        self.assertRedirects(response, self.confirm_url)

    def test_password_page_expires(self):
        self.register()
        self.confirm(code=latest_code())
        session = self.client.session
        setup = session[SETUP_KEY]
        setup["expires"] = time.time() - 1
        session[SETUP_KEY] = setup
        session.save()
        response = self.client.get(self.password_url)
        self.assertRedirects(response, self.confirm_url)

    def test_whole_flow_works_from_a_fresh_browser(self):
        self.register()
        fresh_browser = Client()  # no session, like a student who closed the tab
        response = self.confirm(client=fresh_browser, code=latest_code())
        self.assertRedirects(response, self.password_url)
        self.choose_password(client=fresh_browser)
        self.assertTrue(User.objects.get(username="12345678").is_active)

    def test_wrong_code_does_not_open_the_password_page(self):
        self.register()
        response = self.confirm(code=wrong_version_of(latest_code()))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "not correct")
        self.assertRedirects(self.client.get(self.password_url), self.confirm_url)

    def test_malformed_code_does_not_use_up_an_attempt(self):
        self.register()
        response = self.confirm(code="12ab")
        self.assertContains(response, "exactly 6 digits")
        self.assertEqual(EmailOTP.objects.get().attempts, 0)

    def test_malformed_student_id_is_rejected(self):
        response = self.confirm(student_id="1234", code="123456")
        self.assertContains(response, "exactly 8 digits")

    def test_unknown_id_is_rejected(self):
        self.register()
        response = self.confirm(student_id="99999999", code=latest_code())
        self.assertContains(response, "No unconfirmed registration")

    def test_an_already_active_account_is_not_confirmed_again(self):
        self.register()
        User.objects.filter(username="12345678").update(is_active=True, is_verified=True)
        response = self.confirm(code=latest_code())
        self.assertContains(response, "No unconfirmed registration")

    def test_resend_is_blocked_during_the_cooldown(self):
        self.register()
        response = self.confirm(action="resend")
        self.assertRedirects(response, self.confirm_url)
        self.assertEqual(len(mail.outbox), 1)

    def test_resend_works_after_the_cooldown_and_needs_no_code(self):
        self.register()
        EmailOTP.objects.update(created_at=timezone.now() - timedelta(seconds=61))
        self.confirm(action="resend")
        self.assertEqual(len(mail.outbox), 2)

    def test_registering_an_unconfirmed_id_again_sends_no_new_email(self):
        self.register()
        self.register(full_name="Someone Else")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(User.objects.count(), 1)