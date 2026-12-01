from django.contrib import admin

from .models import QueueToken


@admin.register(QueueToken)
class QueueTokenAdmin(admin.ModelAdmin):
    list_display = ("token_code", "token_date", "patient", "doctor", "status")
    list_filter = ("status", "token_date")
