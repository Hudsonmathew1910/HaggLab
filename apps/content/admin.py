from django.contrib import admin
from django.db.models import F
from .models import Solution, Project, FAQ, SiteSetting, FiverrGig, Product, ClientProject, WebsiteText
from .website_texts import clear_text_cache
from apps.security.models import AuditEvent

class AuditedModelAdmin(admin.ModelAdmin):
    """Logs object changes to AuditEvent."""
    def save_model(self, request, obj, form, change):
        action = 'UPDATE' if change else 'CREATE'
        super().save_model(request, obj, form, change)
        actor = request.user.username if request.user.is_authenticated else 'system'
        AuditEvent.objects.create(
            actor=actor,
            action=f"{obj._meta.model_name.upper()}_{action}",
            object_repr=str(obj),
            ip_address=request.META.get('REMOTE_ADDR', ''),
            details=f"Admin {action.lower()} on {obj._meta.verbose_name}: {obj}"
        )

    def delete_model(self, request, obj):
        actor = request.user.username if request.user.is_authenticated else 'system'
        AuditEvent.objects.create(
            actor=actor,
            action=f"{obj._meta.model_name.upper()}_DELETE",
            object_repr=str(obj),
            ip_address=request.META.get('REMOTE_ADDR', ''),
            details=f"Admin deleted {obj._meta.verbose_name}: {obj}"
        )
        super().delete_model(request, obj)


@admin.register(SiteSetting)
class SiteSettingAdmin(AuditedModelAdmin):
    list_display = ('key', 'label', 'value')
    list_editable = ('value',)
    search_fields = ('key', 'label', 'value')
    readonly_fields = ('key', 'label')


@admin.register(Solution)
class SolutionAdmin(AuditedModelAdmin):
    list_display = ('title', 'slug', 'order', 'published')
    prepopulated_fields = {'slug': ('title',)}
    list_editable = ('order', 'published')
    search_fields = ('title', 'headline', 'problem')
    fieldsets = (
        (None, {'fields': ('title', 'slug', 'headline', 'problem', 'cost_today', 'order', 'published')}),
        ('The fix in 3 steps', {'fields': ('step1_title', 'step1_desc', 'step2_title', 'step2_desc',
                                           'step3_title', 'step3_desc')}),
        ('What to expect', {'fields': ('expected_outcome', 'metrics')}),
        ('Packages (only for a service with no Fiverr gig)', {
            'fields': ('package_summary', 'packages', 'extras', 'requirements'),
            'description': "A service whose Fiverr gig has packages shows the gig's packages, not these."}),
    )


@admin.register(Project)
class ProjectAdmin(AuditedModelAdmin):
    # Try ready is the switch that makes a project public on the live site: tick it here for several at once
    list_display = ('title', 'try_ready', 'published', 'order', 'delivered_count', 'slug')
    prepopulated_fields = {'slug': ('title',)}
    list_filter = ('try_ready', 'published')
    list_editable = ('try_ready', 'published', 'order')
    search_fields = ('title', 'headline', 'problem', 'inside_text')
    filter_horizontal = ('solutions',)
    # The Try it page replaced demo links; hiding the old field keeps it from blocking saves
    exclude = ('demo_url',)
    fieldsets = (
        ('Overview', {'fields': ('title', 'slug', 'headline', 'solutions', 'try_ready', 'published', 'order')}),
        ('Problem & 3-step fix', {'fields': ('problem', 'cost_today', 'step1_title', 'step1_desc',
                                             'step2_title', 'step2_desc', 'step3_title', 'step3_desc')}),
        ('Fit & results', {'fields': ('built_for', 'use_cases', 'measured_text', 'expected_text',
                                      'inside_text', 'delivered_count')}),
        ('Links & media', {'fields': ('demo_note', 'video_url', 'github_url', 'fiverr_gig_slug', 'status')}),
    )


@admin.register(FAQ)
class FAQAdmin(AuditedModelAdmin):
    list_display = ('question', 'page', 'solution_slug', 'order', 'published')
    list_filter = ('page', 'published')
    list_editable = ('order', 'published')
    search_fields = ('question', 'answer')


@admin.register(Product)
class ProductAdmin(AuditedModelAdmin):
    list_display = ('name', 'kind', 'url', 'order', 'published')
    list_editable = ('order', 'published')
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name', 'pitch', 'description')


@admin.register(ClientProject)
class ClientProjectAdmin(AuditedModelAdmin):
    list_display = ('name', 'kind', 'live_url', 'order', 'published')
    list_editable = ('order', 'published')
    prepopulated_fields = {'slug': ('name',)}
    list_filter = ('published',)
    search_fields = ('name', 'kind', 'summary', 'description', 'stack')
    fieldsets = (
        ('Overview', {'fields': ('name', 'slug', 'kind', 'summary', 'description')}),
        ('Stack & links', {'fields': ('stack', 'live_url', 'github_url')}),
        ('Visibility', {'fields': ('published', 'order')}),
    )


@admin.register(FiverrGig)
class FiverrGigAdmin(AuditedModelAdmin):
    list_display = ('title', 'url', 'covers', 'service_pages', 'order', 'active')
    list_editable = ('order', 'active')
    filter_horizontal = ('projects', 'services')
    search_fields = ('title', 'url')
    fieldsets = (
        (None, {'fields': ('title', 'url', 'projects', 'services', 'order', 'active')}),
        ('Shown on the service page', {'fields': ('summary', 'packages', 'extras', 'requirements'),
                                       'description': 'Keep prices and delivery days the same as the gig on Fiverr.'}),
    )

    @admin.display(description='Service pages')
    def service_pages(self, obj):
        return ', '.join(s.title for s in obj.services.all()) or '-'

    @admin.display(description='Projects')
    def covers(self, obj):
        return ', '.join(p.title for p in obj.projects.all()) or '-'


@admin.register(WebsiteText)
class WebsiteTextAdmin(AuditedModelAdmin):
    list_display = ('label', 'page', 'short_text', 'key')
    list_filter = ('page',)
    search_fields = ('key', 'label', 'text', 'default_text')
    readonly_fields = ('key', 'page', 'label', 'default_text')
    actions = ('reset_to_default',)
    fieldsets = (
        ('Where it appears', {'fields': ('page', 'label', 'key')}),
        ('Wording', {'fields': ('text', 'default_text')}),
    )

    @admin.display(description='Current wording')
    def short_text(self, obj):
        value = (obj.text or obj.default_text or '').strip()
        return value[:80] + ('...' if len(value) > 80 else '')

    @admin.action(description='Reset selected texts to default')
    def reset_to_default(self, request, queryset):
        updated = queryset.update(text=F('default_text'))
        clear_text_cache()
        from apps.assistant import knowledge
        knowledge.clear()
        self.message_user(request, f'{updated} website text(s) reset to default.')

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False
