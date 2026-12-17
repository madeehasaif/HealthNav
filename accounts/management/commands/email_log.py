"""Show recent e-mail attempts, e.g.  python manage.py email_log --failed"""
from django.core.management.base import BaseCommand

from accounts.models import EmailLog


class Command(BaseCommand):
    help = "List recent HealthNav e-mail attempts (SENT / FAILED / SKIPPED_DEMO)."

    def add_arguments(self, parser):
        parser.add_argument("--failed", action="store_true", help="Show only failed e-mails (with the error).")
        parser.add_argument("--limit", type=int, default=20)

    def handle(self, *args, **opts):
        qs = EmailLog.objects.all()
        if opts["failed"]:
            qs = qs.filter(status=EmailLog.Status.FAILED)
        rows = list(qs[: opts["limit"]])
        if not rows:
            self.stdout.write("No e-mail records found.")
        for r in rows:
            self.stdout.write(f"{r.created_at:%Y-%m-%d %H:%M}  {r.status:<12} {r.event:<24} {r.recipient}")
            if r.error:
                self.stdout.write(f"    error: {r.error}")
