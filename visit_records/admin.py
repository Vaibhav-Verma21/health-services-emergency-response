from django.contrib import admin
from .models import VisitRecord

@admin.register(VisitRecord)
class VisitRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "attending_doctor", "visit_date", "is_confidential")
    list_filter = ("visit_date", "is_confidential")
    # Encrypted fields are intentionally not shown as list_display_links to avoid bulk decryption
