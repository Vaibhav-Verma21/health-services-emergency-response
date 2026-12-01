import uuid
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from accounts.models import UserRole
from accounts.permissions import RoleRequiredMixin
from staff.models import Staff, StaffType
from .models import EmergencyCategory, EscalationRule, Incident, IncidentStatus, Location
from .services import acknowledge_incident, raise_incident, reassign_incident, update_incident_status


class RaiseEmergencyView(View):
    """Two-tap emergency reporting form with GPS + manual campus landmark fallback and idempotency key."""

    template_name = "emergencies/raise.html"

    def get(self, request):
        categories = EmergencyCategory.objects.filter(is_active=True)
        locations = Location.objects.filter(is_active=True)
        return render(
            request,
            self.template_name,
            {
                "categories": categories,
                "locations": locations,
                "idempotency_key": str(uuid.uuid4()),
            },
        )

    def post(self, request):
        category = get_object_or_404(EmergencyCategory, id=request.POST.get("category_id"))
        location_id = request.POST.get("location_id")
        location = Location.objects.filter(id=location_id).first() if location_id else None
        lat = request.POST.get("latitude")
        lon = request.POST.get("longitude")
        try:
            incident = raise_incident(
                reporter=request.user,
                category=category,
                description=request.POST.get("description", ""),
                contact_phone=request.POST.get("contact_phone", ""),
                location=location,
                manual_location_note=request.POST.get("manual_location_note", ""),
                latitude=float(lat) if lat else None,
                longitude=float(lon) if lon else None,
                attachment=request.FILES.get("attachment"),
                idempotency_key=request.POST.get("idempotency_key"),
                institution_id=getattr(request.user, "institution_id", "campus-main"),
            )
            messages.success(request, f"Emergency {incident.reference_code} raised and routed.")
            return redirect("emergencies:detail", pk=incident.id)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
            return redirect("emergencies:raise")


class IncidentDetailView(LoginRequiredMixin, View):
    template_name = "emergencies/detail.html"

    def get(self, request, pk):
        incident = get_object_or_404(
            Incident.objects.select_related("category", "location", "assigned_to__user", "reporter")
            .prefetch_related("timeline__actor", "assignments__responder__user"),
            id=pk,
        )
        if request.user.role == UserRole.STUDENT_STAFF and incident.reporter_id != request.user.id:
            raise PermissionDenied("You can only view your own reported incidents.")
        if request.user.role == UserRole.DEAN:
            raise PermissionDenied("Dean role cannot access individual incident records.")

        responders = Staff.objects.filter(staff_type=StaffType.EMERGENCY_RESPONDER, is_active=True).select_related("user")
        return render(
            request,
            self.template_name,
            {
                "incident": incident,
                "responders": responders,
                "statuses": IncidentStatus.choices,
            },
        )

    def post(self, request, pk):
        incident = get_object_or_404(Incident, id=pk)
        action = request.POST.get("action")
        try:
            if action == "acknowledge":
                acknowledge_incident(incident=incident, actor=request.user, notes=request.POST.get("notes", ""))
                messages.success(request, "Incident acknowledged.")
            elif action == "update_status":
                update_incident_status(
                    incident=incident,
                    new_status=request.POST.get("status"),
                    actor=request.user,
                    notes=request.POST.get("notes", ""),
                )
                messages.success(request, "Incident status updated.")
            elif action == "reassign":
                responder = get_object_or_404(Staff, id=request.POST.get("responder_id"))
                reassign_incident(incident=incident, new_responder=responder, actor=request.user)
                messages.success(request, "Incident reassigned.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, str(exc))
        return redirect("emergencies:detail", pk=incident.id)


class ResponderInboxView(RoleRequiredMixin, View):
    allowed_roles = (UserRole.EMERGENCY_RESPONDER, UserRole.HEALTH_ADMIN)
    template_name = "emergencies/inbox.html"

    def get(self, request):
        incidents = (
            Incident.objects.select_related("category", "location", "assigned_to__user")
            .order_by("-raised_at")[:50]
        )
        return render(request, self.template_name, {"incidents": incidents})


class EmergencyConfigView(RoleRequiredMixin, View):
    """Health Admin configuration for emergency categories, locations, and escalation rules."""

    allowed_roles = (UserRole.HEALTH_ADMIN,)
    template_name = "emergencies/config.html"

    def get(self, request):
        return render(
            request,
            self.template_name,
            {
                "categories": EmergencyCategory.objects.all(),
                "locations": Location.objects.all(),
                "rules": EscalationRule.objects.select_related("category").order_by("category", "tier"),
            },
        )

    def post(self, request):
        action = request.POST.get("action")
        if action == "add_category":
            EmergencyCategory.objects.create(
                institution_id=request.user.institution_id,
                name=request.POST.get("name"),
                code=request.POST.get("code").upper(),
                default_priority=request.POST.get("default_priority", "HIGH"),
            )
            messages.success(request, "Emergency category added.")
        elif action == "add_location":
            Location.objects.create(
                institution_id=request.user.institution_id,
                name=request.POST.get("name"),
                zone=request.POST.get("zone", ""),
                latitude=float(request.POST["latitude"]) if request.POST.get("latitude") else None,
                longitude=float(request.POST["longitude"]) if request.POST.get("longitude") else None,
            )
            messages.success(request, "Campus location added.")
        elif action == "add_rule":
            cat_id = request.POST.get("category_id")
            EscalationRule.objects.create(
                institution_id=request.user.institution_id,
                category=EmergencyCategory.objects.filter(id=cat_id).first() if cat_id else None,
                tier=int(request.POST.get("tier", 1)),
                ack_timeout_seconds=int(request.POST.get("ack_timeout_seconds", 120)),
                target_role=request.POST.get("target_role", UserRole.HEALTH_ADMIN),
            )
            messages.success(request, "Escalation rule added.")
        return redirect("emergencies:config")
