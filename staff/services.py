from datetime import date, datetime, time, timedelta
from django.core.exceptions import ValidationError
from django.db import transaction

from audit.services import log_audit_event
from .models import AvailabilitySlot, Leave, Roster, Shift, Staff


@transaction.atomic
def assign_roster(*, staff: Staff, shift: Shift, roster_date: date, actor, notes: str = "") -> Roster:
    """Assign a shift to a staff member, preventing conflicts with approved leave or overlapping shifts."""
    if Leave.objects.filter(
        staff=staff,
        status=Leave.Status.APPROVED,
        start_date__lte=roster_date,
        end_date__gte=roster_date,
    ).exists():
        raise ValidationError("Cannot assign roster: staff member has approved leave on this date.")

    existing = Roster.objects.filter(staff=staff, roster_date=roster_date).select_related("shift")
    for item in existing:
        if item.shift_id == shift.id:
            raise ValidationError("Staff member is already assigned to this shift.")
        if item.shift.start_time < shift.end_time and shift.start_time < item.shift.end_time:
            raise ValidationError(f"Conflicting shift on {roster_date}: overlaps with {item.shift.name}.")

    roster = Roster.objects.create(
        institution_id=staff.institution_id,
        staff=staff,
        shift=shift,
        roster_date=roster_date,
        notes=notes,
    )
    log_audit_event(
        actor=actor,
        action="ROSTER_ASSIGNED",
        target_type="Roster",
        target_id=str(roster.id),
        metadata={"staff_id": str(staff.id), "date": str(roster_date)},
    )
    return roster


@transaction.atomic
def generate_availability_slots(
    *,
    doctor: Staff,
    slot_date: date,
    start_time: time,
    end_time: time,
    duration_minutes: int = 20,
    actor=None,
) -> list[AvailabilitySlot]:
    """Generate non-overlapping appointment slots for a medical officer."""
    if end_time <= start_time:
        raise ValidationError("End time must be after start time.")
    if Leave.objects.filter(
        staff=doctor,
        status=Leave.Status.APPROVED,
        start_date__lte=slot_date,
        end_date__gte=slot_date,
    ).exists():
        raise ValidationError("Cannot generate slots on an approved leave date.")

    created_slots = []
    cursor = datetime.combine(slot_date, start_time)
    limit = datetime.combine(slot_date, end_time)
    step = timedelta(minutes=duration_minutes)

    while cursor + step <= limit:
        slot, created = AvailabilitySlot.objects.get_or_create(
            doctor=doctor,
            slot_date=slot_date,
            start_time=cursor.time(),
            defaults={
                "institution_id": doctor.institution_id,
                "end_time": (cursor + step).time(),
            },
        )
        if created:
            created_slots.append(slot)
        cursor += step

    if actor and created_slots:
        log_audit_event(
            actor=actor,
            action="SLOTS_GENERATED",
            target_type="Staff",
            target_id=str(doctor.id),
            metadata={"date": str(slot_date), "count": len(created_slots)},
        )
    return created_slots
