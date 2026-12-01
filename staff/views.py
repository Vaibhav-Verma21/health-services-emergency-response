from datetime import date, time
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View

from accounts.models import User, UserRole
from accounts.permissions import RoleRequiredMixin
from .models import AvailabilitySlot, Leave, Roster, Shift, Staff, StaffType
from .services import assign_roster, generate_availability_slots


class DoctorDirectoryView(RoleRequiredMixin, View):
    """Browse medical officers and their available slots."""

    allowed_roles = (
        UserRole.STUDENT_STAFF,
        UserRole.MEDICAL_OFFICER,
        UserRole.NURSING_STAFF,
        UserRole.HEALTH_ADMIN,
    )
    template_name = "staff/directory.html"

    def get(self, request):
        dept = request.GET.get("department", "").strip()
        doctors = Staff.objects.filter(
            staff_type=StaffType.MEDICAL_OFFICER,
            is_active=True,
        ).select_related("user")
        if dept:
            doctors = doctors.filter(department__icontains=dept)
        today = timezone.localdate()
        open_slots = (
            AvailabilitySlot.objects.filter(
                slot_date__gte=today,
                is_booked=False,
                is_blocked=False,
            )
            .select_related("doctor__user")
            .order_by("slot_date", "start_time")[:40]
        )
        return render(
            request,
            self.template_name,
            {"doctors": doctors, "open_slots": open_slots, "department": dept},
        )


class StaffRosterManageView(RoleRequiredMixin, View):
    """Health Centre Admin view to manage staff, shifts, rosters, and availability slots."""

    allowed_roles = (UserRole.HEALTH_ADMIN,)
    template_name = "staff/manage.html"

    def get(self, request):
        staff_list = Staff.objects.select_related("user").order_by("staff_type", "user__first_name")
        shifts = Shift.objects.all().order_by("start_time")
        rosters = Roster.objects.select_related("staff__user", "shift").order_by("-roster_date")[:30]
        leaves = Leave.objects.select_related("staff__user").order_by("-start_date")[:20]
        eligible_users = User.objects.filter(
            role__in=[UserRole.MEDICAL_OFFICER, UserRole.NURSING_STAFF, UserRole.EMERGENCY_RESPONDER],
            staff_profile__isnull=True,
        )
        return render(
            request,
            self.template_name,
            {
                "staff_list": staff_list,
                "shifts": shifts,
                "rosters": rosters,
                "leaves": leaves,
                "eligible_users": eligible_users,
                "today": timezone.localdate(),
            },
        )

    def post(self, request):
        action = request.POST.get("action")
        try:
            if action == "toggle_duty":
                s = get_object_or_404(Staff, id=request.POST.get("staff_id"))
                s.is_on_duty = not s.is_on_duty
                s.save(update_fields=["is_on_duty", "updated_at"])
                messages.success(request, f"Updated duty status for {s.user.get_full_name() or s.user.username}.")
            elif action == "create_staff":
                user = get_object_or_404(User, id=request.POST.get("user_id"))
                Staff.objects.create(
                    institution_id=user.institution_id,
                    user=user,
                    staff_type=user.role,
                    department=request.POST.get("department", "General Medicine"),
                    designation=request.POST.get("designation", ""),
                    qualification=request.POST.get("qualification", ""),
                    consultation_room=request.POST.get("consultation_room", ""),
                )
                messages.success(request, "Staff profile created.")
            elif action == "assign_roster":
                s = get_object_or_404(Staff, id=request.POST.get("staff_id"))
                shift = get_object_or_404(Shift, id=request.POST.get("shift_id"))
                r_date = date.fromisoformat(request.POST.get("roster_date"))
                assign_roster(staff=s, shift=shift, roster_date=r_date, actor=request.user)
                messages.success(request, "Roster assigned.")
            elif action == "generate_slots":
                doc = get_object_or_404(Staff, id=request.POST.get("doctor_id"))
                s_date = date.fromisoformat(request.POST.get("slot_date"))
                start_t = time.fromisoformat(request.POST.get("start_time"))
                end_t = time.fromisoformat(request.POST.get("end_time"))
                dur = int(request.POST.get("duration", 20))
                slots = generate_availability_slots(
                    doctor=doc,
                    slot_date=s_date,
                    start_time=start_t,
                    end_time=end_t,
                    duration_minutes=dur,
                    actor=request.user,
                )
                messages.success(request, f"Generated {len(slots)} availability slots.")
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        return redirect("staff:manage")


class MyScheduleView(RoleRequiredMixin, View):
    """Medical Officer own schedule & availability management."""

    allowed_roles = (UserRole.MEDICAL_OFFICER,)
    template_name = "staff/my_schedule.html"

    def get(self, request):
        staff_profile = get_object_or_404(Staff, user=request.user)
        slots = AvailabilitySlot.objects.filter(
            doctor=staff_profile,
            slot_date__gte=timezone.localdate(),
        ).order_by("slot_date", "start_time")
        return render(
            request,
            self.template_name,
            {"staff_profile": staff_profile, "slots": slots, "today": timezone.localdate()},
        )

    def post(self, request):
        staff_profile = get_object_or_404(Staff, user=request.user)
        action = request.POST.get("action")
        try:
            if action == "toggle_duty":
                staff_profile.is_on_duty = not staff_profile.is_on_duty
                staff_profile.save(update_fields=["is_on_duty", "updated_at"])
                messages.success(request, "Duty status updated.")
            elif action == "generate_slots":
                s_date = date.fromisoformat(request.POST.get("slot_date"))
                start_t = time.fromisoformat(request.POST.get("start_time"))
                end_t = time.fromisoformat(request.POST.get("end_time"))
                slots = generate_availability_slots(
                    doctor=staff_profile,
                    slot_date=s_date,
                    start_time=start_t,
                    end_time=end_t,
                    duration_minutes=int(request.POST.get("duration", 20)),
                    actor=request.user,
                )
                messages.success(request, f"Generated {len(slots)} slots.")
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        return redirect("staff:my_schedule")
