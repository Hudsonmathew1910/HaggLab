from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Count
from django.utils import timezone

from apps.instagram import service
from apps.instagram.models import InboundMessage


class Command(BaseCommand):
    help = ('Answer Instagram messages still waiting, for example after a restart. Run every few minutes. "0 handled" is '
            'normal: the website answers new messages itself. The second line shows what arrived in the last 24 hours.')

    def handle(self, *args, **options):
        self.stdout.write(f'{service.process_pending()} waiting message(s) handled')
        rows = (InboundMessage.objects.filter(received_at__gte=timezone.now() - timedelta(hours=24)).order_by()
                .values_list('status', 'note').annotate(n=Count('id')).order_by('status', 'note'))
        seen = ', '.join(f'{n} {status}' + (f' ({note})' if note else '') for status, note, n in rows)
        self.stdout.write(f'setting: {service.switch_state()}; received in the last 24 hours: {seen or "none"}')
