from django.contrib import admin

from .models import Conversation, InstagramUsage, Lead


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False


@admin.register(Conversation)
class ConversationAdmin(ReadOnly):
    list_display = ('short_key', 'last_user_at', 'handed_off', 'handoff_reason', 'is_fiverr', 'lead_step')
    list_filter = ('handed_off', 'is_fiverr')
    fields = readonly_fields = ('short_key', 'last_user_at', 'handed_off', 'handoff_reason', 'is_fiverr', 'lead_step')
    actions = ['take_over', 'give_back']

    @admin.action(description='Take over: Haggi stops replying', permissions=['change'])
    def take_over(self, request, queryset):
        queryset.update(handed_off=True, handoff_reason='taken over in the admin', lead_step='')

    @admin.action(description='Give back to Haggi', permissions=['change'])
    def give_back(self, request, queryset):
        queryset.update(handed_off=False, handoff_reason='')


@admin.register(Lead)
class LeadAdmin(ReadOnly):
    list_display = ('kind', 'username', 'handled', 'emailed', 'created_at')
    list_filter = ('kind', 'handled')
    readonly_fields = ('kind', 'username', 'summary', 'emailed', 'created_at')
    fields = readonly_fields + ('handled',)


@admin.register(InstagramUsage)
class InstagramUsageAdmin(ReadOnly):
    list_display = ('day', 'calls')
    readonly_fields = ('day', 'calls')
