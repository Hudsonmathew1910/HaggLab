import uuid
from unittest import mock

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.instagram import client, service


class Command(BaseCommand):
    help = ('Try a DM conversation on this computer. Nothing is sent to Instagram or emailed, and nothing is kept in the '
            'database. It does use the real AI keys. Example: manage.py instagram_simulate "Hi" "How much is a chatbot?"')

    def add_arguments(self, parser):
        parser.add_argument('messages', nargs='+')

    def handle(self, *args, **options):
        def show(_igsid, text, buttons=()):
            self.stdout.write(f'Haggi:   {text}' + (f'\n         [{"] [".join(buttons)}]' if buttons else ''))

        with (transaction.atomic(), mock.patch.object(client, 'send_text', show),
              mock.patch.object(client, 'get_username', return_value=''),
              mock.patch.object(service, 'enabled', return_value=True),
              mock.patch('apps.instagram.notify.email_configured', return_value=False)):
            for text in options['messages']:
                self.stdout.write(f'\nVisitor: {text}')
                service.receive({'type': 'message', 'user': 'simulated', 'mid': uuid.uuid4().hex, 'text': text,
                                 'sent_at': timezone.now()})
                msg = service.InboundMessage.objects.select_related('conversation').latest('id')
                status, note = service.handle(msg)
                if status != 'done':
                    self.stdout.write(f'(no reply: {note})')
            transaction.set_rollback(True)
