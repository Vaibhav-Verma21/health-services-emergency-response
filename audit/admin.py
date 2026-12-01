from django.contrib import admin

from .models import AuditLog, HealthRecordAccessLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "action", "actor", "actor_role", "target_type", "target_id")
    readonly_fields = ("id", "institution_id", "actor", "actor_role", "action", "target_type", "target_id", "metadata", "ip_address", "created_at")


@admin.register(HealthRecordAccessLog)
class HealthRecordAccessLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "access_type", "actor", "actor_role", "visit_record_id", "patient_id")
    readonly_fields = ("id", "institution_id", "actor", "actor_role", "visit_record_id", "patient_id", "access_type", "reason", "ip_address", "created_at")
