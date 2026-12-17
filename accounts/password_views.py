"""Forgot / reset password for the four portals, built on Django's own password-reset framework.

* Tokens are Django's (HMAC, time-limited by PASSWORD_RESET_TIMEOUT, invalid after the password changes => single use).
* The "request" page always shows the same answer, so it never reveals whether an e-mail has an account.
* A reset only works inside the user's own portal (role must match) and never for demo accounts.
* It changes the password only: approval and operational status are never touched, and nobody is logged in.
"""
from django.conf import settings
from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm
from django.template import loader
from django.urls import reverse

from core.forms import StyledFormMixin

from . import emails
from .models import User
from .views import PORTALS

Role = User.Role
NAMESPACE = {"patient": "patient", "doctor": "doctor", "hospital": "hospital", "admin": "adminportal"}


class PortalPasswordResetForm(StyledFormMixin, PasswordResetForm):
    def __init__(self, *args, portal, **kwargs):
        self.portal = portal
        super().__init__(*args, **kwargs)
        self.fields["email"].widget.attrs["placeholder"] = "Registered email address"

    def get_users(self, email):
        """Active, non-demo users of THIS portal's role with a usable password (case-insensitive e-mail)."""
        users = User.objects.filter(email__iexact=email.strip(), is_active=True, is_demo=False, role=PORTALS[self.portal]["role"])
        return (u for u in users if u.has_usable_password())

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email, html_email_template_name=None):
        user = context["user"]
        context = {
            **context,
            "reset_url": emails.absolute_url(f"{NAMESPACE[self.portal]}:password_reset_confirm", uidb64=context["uid"], token=context["token"]),
            "portal_title": PORTALS[self.portal]["title"],
            "valid_minutes": settings.PASSWORD_RESET_TIMEOUT // 60,
        }
        subject = "".join(loader.render_to_string(subject_template_name, context).splitlines()).strip()
        body = loader.render_to_string(email_template_name, context)
        # Not tied to a DB change, so send now; failures are logged and never shown to the visitor.
        emails.send_event_email(user, "password_reset", subject, body, dedupe_key=None, after_commit=False)


class PortalMixin:
    @property
    def portal(self):
        return self.kwargs["portal"]

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(cfg=PORTALS[self.portal], portal=self.portal, login_url=self.ns_url("login"), request_new_url=self.ns_url("password_reset"))
        return ctx

    def ns_url(self, name):
        return reverse(f"{NAMESPACE[self.portal]}:{name}")


class PortalPasswordResetView(PortalMixin, auth_views.PasswordResetView):
    form_class = PortalPasswordResetForm
    template_name = "accounts/password_reset_form.html"
    email_template_name = "emails/password_reset.txt"
    subject_template_name = "emails/password_reset_subject.txt"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["portal"] = self.portal
        return kwargs

    def get_success_url(self):
        return self.ns_url("password_reset_done")


class PortalPasswordResetDoneView(PortalMixin, auth_views.PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class PortalSetPasswordForm(StyledFormMixin, SetPasswordForm):
    pass


class PortalPasswordResetConfirmView(PortalMixin, auth_views.PasswordResetConfirmView):
    form_class = PortalSetPasswordForm
    template_name = "accounts/password_reset_confirm.html"
    post_reset_login = False  # never log anyone in automatically

    def get_user(self, uidb64):
        user = super().get_user(uidb64)
        if user is None or user.is_demo or not user.is_active or user.role != PORTALS[self.portal]["role"]:
            return None  # shown as "invalid or expired link": a link only works in the owner's own portal
        return user

    def get_success_url(self):
        return self.ns_url("password_reset_complete")


class PortalPasswordResetCompleteView(PortalMixin, auth_views.PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"
