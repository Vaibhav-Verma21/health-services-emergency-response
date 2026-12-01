from django.contrib import admin

from .models import AvailabilitySlot, Leave, Roster, Shift, Staff


@admin.register(Staff)
class StaffAdmin(admin.ModelAdmin):
    list_display = ("user", "staff_type", "department", "is_on_duty", "is_active")
    list_filter = ("staff_type", "department", "is_on_duty", "is_active")


admin.site.register(Shift)
admin.site.register(Roster)
admin.site.register(Leave)
admin.site.register(AvailabilitySlot)
