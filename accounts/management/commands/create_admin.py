import getpass

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = "Create an administrator account (administrators can never self-register)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--name", default="Platform Administrator")
        parser.add_argument("--password", help="Optional. If omitted you are asked for it securely.")

    def handle(self, *args, **opts):
        email = opts["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise CommandError(f"A user with email {email} already exists.")
        password = opts["password"] or getpass.getpass("Password: ")
        if not opts["password"] and password != getpass.getpass("Password (again): "):
            raise CommandError("Passwords did not match.")
        try:
            password_validation.validate_password(password)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages))
        User.objects.create_superuser(email, password, full_name=opts["name"])
        self.stdout.write(self.style.SUCCESS(f"Administrator {email} created."))
