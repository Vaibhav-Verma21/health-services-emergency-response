from django.contrib import admin

from .models import EmergencyCategory, EscalationRule, Incident, IncidentAssignment, IncidentTimeline, Location


admin.site.register(Location)
admin.site.register(EmergencyCategory)
admin.site.register(EscalationRule)
admin.site.register(Incident)
admin.site.register(IncidentAssignment)
admin.site.register(IncidentTimeline)
