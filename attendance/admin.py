from django.contrib import admin

from . import services
from .models import AttendanceRecord, AuditLog, Decision, Employee, RuleSettings, Site
from .timeutil import clock


@admin.register(RuleSettings)
class RuleSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ["employee", "date", "clock_in", "clock_out", "adjust_reason"]
    list_filter = ["employee__site"]
    # Corrections go through the app so they keep a reason and an audit entry.
    readonly_fields = ["employee", "date", "adjusted_in", "adjusted_out", "adjust_reason"]

    def save_model(self, request, obj, form, change):
        punches = {"clock_in", "clock_out"} & set(form.changed_data)
        if change and punches:
            old = AttendanceRecord.objects.get(pk=obj.pk)
            before = f"{clock(old.effective_in) or '-'} to {clock(old.effective_out) or '-'}"
            services.clear_after_new_punch(obj, before)
        else:
            super().save_model(request, obj, form, change)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "site"]
    list_filter = ["site"]


@admin.register(Decision)
class DecisionAdmin(admin.ModelAdmin):
    list_display = ["record", "flag_type", "action", "minutes", "reason", "decided_at"]

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["record", "message", "created_at"]

    def has_change_permission(self, request, obj=None):
        return False


admin.site.register(Site)
