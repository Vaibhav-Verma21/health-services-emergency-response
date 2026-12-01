import secrets
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import UserRole
from staff.models import AvailabilitySlot
from .models import ACTIVE_APPOINTMENT_STATUSES, Appointment, AppointmentStatus


def _generate_reference() -> str:
    today_str = timezone.localdate().strftime("%Y%m%d")
    suffix = secrets.token_hex(3).upper()
    return f"APT-{today_str}-{suffix}"


def _append_history(appointment: Appointment, status: str, actor, note: str = "") -> list:
    history = list(appointment.history or [])
    history.append(
        {
            "status": status,
            "actor_id": str(actor.id) if actor else None,
            "timestamp": timezone.now().isoformat(),
            "note": note,
        }
    )
    return history


@transaction.atomic
def book_appointment(*, patient, slot_id, reason: str = "", actor=None) -> Appointment:
    """Atomically book an available slot using row-level locking to prevent double-booking."""
    slot = (
        AvailabilitySlot.objects.select_for_update()
        .select_related("doctor__user")
        .filter(id=slot_id)
        .first()
    )
    if not slot:
        raise ValidationError("Selected availability slot does not exist.")
    if slot.slot_date < timezone.localdate():
        raise ValidationError("Cannot book an appointment in the past.")
    if slot.is_blocked or slot.is_booked:
        raise ValidationError("This slot is no longer available.")

    # Check overlapping active appointment for the same patient
    overlap = Appointment.objects.filter(
        patient=patient,
        appointment_date=slot.slot_date,
        status__in=ACTIVE_APPOINTMENT_STATUSES,
        start_time__lt=slot.end_time,
        end_time__gt=slot.start_time,
    ).exists()
    if overlap:
        raise ValidationError("You already have an overlapping appointment at this time.")

    slot.is_booked = True
    slot.save(update_fields=["is_booked"])

    try:
        appointment = Appointment.objects.create(
            institution_id=slot.institution_id,
            reference_code=_generate_reference(),
            patient=patient,
            doctor=slot.doctor,
            slot=slot,
            appointment_date=slot.slot_date,
            start_time=slot.start_time,
            end_time=slot.end_time,
            status=AppointmentStatus.CONFIRMED,
            reason=reason[:255],
            history=[
                {
                    "status": AppointmentStatus.CONFIRMED,
                    "actor_id": str((actor or patient).id),
                    "timestamp": timezone.now().isoformat(),
                    "note": "Appointment booked",
                }
            ],
        )
    except IntegrityError as exc:
        raise ValidationError("Slot was just booked by another user.") from exc

    from notifications.services import send_user_notification

    send_user_notification(
        user=patient,
        title="Appointment Confirmed",
        message=f"Appointment {appointment.reference_code} on {slot.slot_date} at {slot.start_time:%H:%M} is confirmed.",
        category="APPOINTMENT",
    )
    return appointment


@transaction.atomic
def reschedule_appointment(*, appointment: Appointment, new_slot_id, actor) -> Appointment:
    """Atomically reschedule an appointment to a new slot."""
    locked_appt = Appointment.objects.select_for_update().get(id=appointment.id)
    if actor.role == UserRole.STUDENT_STAFF and locked_appt.patient_id != actor.id:
        raise PermissionDenied("You can only reschedule your own appointments.")
    if locked_appt.status in {AppointmentStatus.CANCELLED, AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW}:
        raise ValidationError("Completed or cancelled appointments cannot be rescheduled.")

    new_slot = AvailabilitySlot.objects.select_for_update().filter(id=new_slot_id).first()
    if not new_slot or new_slot.is_blocked or new_slot.is_booked:
        raise ValidationError("Selected new slot is unavailable.")
    if new_slot.slot_date < timezone.localdate():
        raise ValidationError("Cannot reschedule to a past date.")

    if locked_appt.slot_id:
        old_slot = AvailabilitySlot.objects.select_for_update().filter(id=locked_appt.slot_id).first()
        if old_slot:
            old_slot.is_booked = False
            old_slot.save(update_fields=["is_booked"])

    new_slot.is_booked = True
    new_slot.save(update_fields=["is_booked"])

    locked_appt.doctor = new_slot.doctor
    locked_appt.slot = new_slot
    locked_appt.appointment_date = new_slot.slot_date
    locked_appt.start_time = new_slot.start_time
    locked_appt.end_time = new_slot.end_time
    locked_appt.status = AppointmentStatus.CONFIRMED
    locked_appt.history = _append_history(
        locked_appt, AppointmentStatus.CONFIRMED, actor, f"Rescheduled to {new_slot.slot_date} {new_slot.start_time:%H:%M}"
    )
    locked_appt.save()
    return locked_appt


@transaction.atomic
def cancel_appointment(*, appointment: Appointment, actor, reason: str = "") -> Appointment:
    """Cancel an appointment and release its slot."""
    locked_appt = Appointment.objects.select_for_update().get(id=appointment.id)
    if actor.role == UserRole.STUDENT_STAFF and locked_appt.patient_id != actor.id:
        raise PermissionDenied("You can only cancel your own appointments.")
    if locked_appt.status in {AppointmentStatus.CANCELLED, AppointmentStatus.COMPLETED}:
        raise ValidationError("Appointment is already finalized.")

    if locked_appt.slot_id:
        old_slot = AvailabilitySlot.objects.select_for_update().filter(id=locked_appt.slot_id).first()
        if old_slot:
            old_slot.is_booked = False
            old_slot.save(update_fields=["is_booked"])

    locked_appt.status = AppointmentStatus.CANCELLED
    locked_appt.history = _append_history(locked_appt, AppointmentStatus.CANCELLED, actor, reason or "Cancelled")
    locked_appt.save(update_fields=["status", "history", "updated_at"])
    return locked_appt


@transaction.atomic
def update_appointment_status(*, appointment: Appointment, new_status: str, actor) -> Appointment:
    """Update appointment status (Check-in, Completed, No Show) with role checks."""
    if actor.role not in {UserRole.MEDICAL_OFFICER, UserRole.NURSING_STAFF, UserRole.HEALTH_ADMIN}:
        raise PermissionDenied("Only clinical or admin staff can update appointment status.")
    if new_status not in dict(AppointmentStatus.choices):
        raise ValidationError("Invalid appointment status.")
    locked_appt = Appointment.objects.select_for_update().get(id=appointment.id)
    locked_appt.status = new_status
    locked_appt.history = _append_history(locked_appt, new_status, actor)
    locked_appt.save(update_fields=["status", "history", "updated_at"])
    return locked_appt
