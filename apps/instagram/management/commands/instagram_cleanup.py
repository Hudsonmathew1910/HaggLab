from django.core.management import call_command
from django.core.management.base import BaseCommand

from apps.instagram import service


class Command(BaseCommand):
    help = 'Delete old Instagram chats and leads, and expired website sessions (which hold website Haggi chats). Run daily.'

    def handle(self, *args, **options):
        for name, count in service.cleanup().items():
            self.stdout.write(f'{name}: {count}')
        call_command('clearsessions')
        self.stdout.write('expired website sessions cleared')
