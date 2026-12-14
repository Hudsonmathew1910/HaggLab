"""
What the Instagram bridge has to remember. Kept small on purpose, and removed by `manage.py instagram_cleanup`:
- Conversation: who to reply to, the last few turns, and whether a person has taken over.
- InboundMessage: the queue, and the record that stops a message being answered twice. Its text is wiped once handled.
- Lead: what a visitor chose to send us.
- InstagramUsage: AI calls made for Instagram today, so DMs cannot use up the website's AI limit.
"""
import hashlib
import hmac

from django.conf import settings
from django.db import models


def private_hash(value):
    """A one-way code for an Instagram ID, safe to show in logs and the admin."""
    return hmac.new(settings.SECRET_KEY.encode(), f'instagram:{value}'.encode(), hashlib.sha256).hexdigest()


class Conversation(models.Model):
    key = models.CharField(max_length=64, unique=True, editable=False)
    igsid = models.CharField('Instagram-scoped ID', max_length=64, editable=False)  # needed to reply; never logged
    history = models.JSONField(default=list, blank=True)
    disclosed = models.BooleanField(default=False)  # the "I am an AI assistant" message was sent
    is_fiverr = models.BooleanField('Came from Fiverr', default=False)
    handed_off = models.BooleanField('With a person (Haggi is silent)', default=False)
    handoff_reason = models.CharField(max_length=60, blank=True)
    lead_step = models.CharField(max_length=20, blank=True)  # '' / offered / problem / timeline / budget / done / declined
    lead_data = models.JSONField(default=dict, blank=True)
    sent = models.JSONField(default=list, blank=True)  # hashes of our last replies, to recognise their echoes
    last_user_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-last_user_at']

    def __str__(self):
        return f'Instagram chat {self.short_key}'

    @property
    def short_key(self):
        return self.key[:8]


class InboundMessage(models.Model):
    STATUS = [(s, s) for s in ('pending', 'working', 'sending', 'done', 'skipped', 'failed')]
    mid_hash = models.CharField(max_length=64, unique=True, editable=False)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    text = models.TextField(blank=True)
    sent_at = models.DateTimeField()
    status = models.CharField(max_length=10, choices=STATUS, default='pending', db_index=True)
    note = models.CharField(max_length=60, blank=True)
    received_at = models.DateTimeField(auto_now_add=True, db_index=True)
    claimed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['id']


class Lead(models.Model):
    KINDS = [('lead', 'Project lead'), ('handoff', 'Asked for a person')]
    kind = models.CharField(max_length=10, choices=KINDS)
    conversation = models.ForeignKey(Conversation, on_delete=models.SET_NULL, null=True, blank=True)
    username = models.CharField(max_length=60, blank=True)
    summary = models.TextField()
    emailed = models.BooleanField(default=False)
    handled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Instagram lead'

    def __str__(self):
        return f'{self.get_kind_display()} ({self.created_at:%Y-%m-%d})'


class InstagramUsage(models.Model):
    day = models.DateField(unique=True)
    calls = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-day']
        verbose_name = 'Instagram AI usage (per day)'
        verbose_name_plural = 'Instagram AI usage (per day)'
