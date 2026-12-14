from django.core.management.base import BaseCommand

from apps.subscriptions.services import run_renewal_reminders


class Command(BaseCommand):
    help = "Send subscription renewal reminders and expire subscriptions past the grace period. Run daily."

    def handle(self, *args, **options):
        result = run_renewal_reminders()
        self.stdout.write(self.style.SUCCESS(f"Done: {result}"))
