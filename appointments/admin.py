from django.contrib import admin

from .models import Appointment


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("reference_code", "patient", "doctor", "appointment_date", "start_time", "status")
    list_filter = ("status", "appointment_date")
