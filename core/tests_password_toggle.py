"""Server-side checks that go with the Show/Hide Password feature (the toggle itself is front-end JavaScript).

Verifies that every password field is still rendered hidden (type="password"), never pre-filled, that the
script that adds the eye toggle is loaded, and that password validation / reset still behave as before.
Run with:  python manage.py test core.tests_password_toggle
"""
import re

from django.contrib.auth.tokens import default_token_generator
from django.test import Client
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from accounts.models import User

from .tests import PW, BaseCase

SECRET = "Zx9!Unique-Secret-Value"


def password_inputs(html):
    return re.findall(r"<input[^>]*type=\"password\"[^>]*>", html)


class PasswordFieldsRenderHidden(BaseCase):
    def test_pages_render_hidden_unfilled_password_fields_and_load_the_script(self):
        pages = (("patient:login", 1), ("doctor:login", 1), ("hospital:login", 1), ("adminportal:login", 1),
                 ("patient:register", 2), ("doctor:register", 2), ("hospital:register", 2))
        for name, expected in pages:
            html = self.client.get(reverse(name)).content.decode()
            inputs = password_inputs(html)
            self.assertEqual(len(inputs), expected, name)
            for tag in inputs:
                self.assertNotIn("value=", tag, name)       # never pre-filled
            self.assertIn("js/healthnav.js", html, name)    # the script that adds the eye toggle

    def test_registration_validation_still_works_and_password_is_not_echoed(self):
        r = self.client.post(reverse("patient:register"), {"email": "x@test.com", "password1": SECRET, "password2": "Different#Pass1"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "The two passwords do not match.")
        self.assertNotContains(r, SECRET)
        self.assertFalse(User.objects.filter(email="x@test.com").exists())

    def test_login_still_works_and_wrong_password_is_not_echoed(self):
        User.objects.create_user("p@test.com", PW, full_name="Pat")
        r = self.client.post(reverse("patient:login"), {"email": "p@test.com", "password": SECRET})
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, SECRET)
        self.assertEqual(self.client.post(reverse("patient:login"), {"email": "p@test.com", "password": PW}).status_code, 302)

    def test_admin_change_password_page_has_three_hidden_fields(self):
        self.make_admin()
        c = Client()
        self.login(c, "adminportal", "admin@test.com")
        html = c.get(reverse("adminportal:settings")).content.decode()
        self.assertEqual(len(password_inputs(html)), 3)
        self.assertIn("js/healthnav.js", html)


class ResetPageStillValidates(BaseCase):
    def test_reset_confirm_page_two_fields_validation_and_success(self):
        user = User.objects.create_user("p@test.com", PW, full_name="Pat")
        uid, token = urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)
        r = self.client.get(reverse("patient:password_reset_confirm", args=[uid, token]), follow=True)
        self.assertEqual(len(password_inputs(r.content.decode())), 2)
        url = r.redirect_chain[-1][0]
        r = self.client.post(url, {"new_password1": SECRET, "new_password2": "Different#Pass1"})
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, SECRET)
        user.refresh_from_db()
        self.assertTrue(user.check_password(PW))            # nothing changed
        r = self.client.post(url, {"new_password1": SECRET, "new_password2": SECRET})
        self.assertRedirects(r, reverse("patient:password_reset_complete"))
        user.refresh_from_db()
        self.assertTrue(user.check_password(SECRET))
