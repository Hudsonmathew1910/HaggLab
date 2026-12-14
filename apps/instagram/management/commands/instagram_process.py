from django.core.management.base import BaseCommand

from apps.instagram import service


class Command(BaseCommand):
    help = 'Answer Instagram messages still waiting, for example after a restart. Run every few minutes.'

    def handle(self, *args, **options):
        self.stdout.write(f'{service.process_pending()} message(s) handled')
