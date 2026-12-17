"""E-mail backend that always fails; used only by the automated tests."""
from django.core.mail.backends.base import BaseEmailBackend


class FailingBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        raise RuntimeError("simulated SMTP failure")
