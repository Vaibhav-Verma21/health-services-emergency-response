from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from accounts.models import UserRole
from audit.services import log_health_record_access
from appointments.models import Appointment, AppointmentStatus
from staff.models import Staff

from .models import VisitRecord


def _assert_can_access(actor, record: VisitRecord) -> None:
    """Raise PermissionDenied if actor cannot access this visit record."""
    role = actor.role
    if role == UserRole.STUDENT_STAFF:
        if record.patient_id != actor.id:
            raise PermissionDenied("You can only access your own health records.")
    elif role == UserRole.MEDICAL_OFFICER:
        pass  # Can access any record they attend
    elif role in {UserRole.DEAN, UserRole.SYSTEM_ADMIN}:
        raise PermissionDenied("Your role is not permitted to access individual health records.")
    elif role not in {UserRole.NURSING_STAFF, UserRole.HEALTH_ADMIN}:
        raise PermissionDenied("Access denied.")


@transaction.atomic
def create_visit_record(
    *,
    actor,
    patient,
    appointment: Appointment | None = None,
    form_data: dict,
    institution_id: str = "campus-main",
    ip_address: str | None = None,
) -> VisitRecord:
    """Create a new encrypted visit record. Only Medical Officers may create records."""
    if actor.role != UserRole.MEDICAL_OFFICER:
        raise PermissionDenied("Only Medical Officers can create visit records.")

    staff_profile = Staff.objects.filter(user=actor).first()
    if not staff_profile:
        raise PermissionDenied("You must have a staff profile to create visit records.")

    record = VisitRecord.objects.create(
        institution_id=institution_id,
        patient=patient,
        appointment=appointment,
        attending_doctor=staff_profile,
        visit_date=timezone.localdate(),
        chief_complaint=form_data.get("chief_complaint", ""),
        history_of_present_illness=form_data.get("history_of_present_illness", ""),
        examination_findings=form_data.get("examination_findings", ""),
        diagnosis=form_data.get("diagnosis", ""),
        treatment_plan=form_data.get("treatment_plan", ""),
        medications_prescribed=form_data.get("medications_prescribed", ""),
        follow_up_instructions=form_data.get("follow_up_instructions", ""),
        doctor_notes=form_data.get("doctor_notes", ""),
        is_confidential=bool(form_data.get("is_confidential", False)),
    )

    if appointment and appointment.status not in {AppointmentStatus.COMPLETED}:
        appointment.status = AppointmentStatus.COMPLETED
        appointment.save(update_fields=["status", "updated_at"])

    log_health_record_access(
        actor=actor,
        visit_record_id=record.id,
        patient_id=record.patient_id,
        access_type="CREATE",
        reason="Medical Officer created visit record",
        ip_address=ip_address,
        institution_id=institution_id,
    )
    return record


def get_visit_record(*, actor, record_id, ip_address: str | None = None) -> VisitRecord:
    """Fetch and log access to a single visit record with strict role enforcement."""
    record = VisitRecord.objects.select_related("patient", "attending_doctor__user", "appointment").get(id=record_id)
    _assert_can_access(actor, record)
    log_health_record_access(
        actor=actor,
        visit_record_id=record.id,
        patient_id=record.patient_id,
        access_type="READ",
        ip_address=ip_address,
        institution_id=record.institution_id,
    )
    return record


def get_patient_records(*, actor, patient, ip_address: str | None = None) -> list[VisitRecord]:
    """Return all visit records for a patient, enforcing role-based access."""
    if actor.role == UserRole.STUDENT_STAFF and actor.id != patient.id:
        raise PermissionDenied("You can only view your own records.")
    if actor.role in {UserRole.DEAN, UserRole.SYSTEM_ADMIN}:
        raise PermissionDenied("Your role is not permitted to access individual health records.")

    records = list(
        VisitRecord.objects.filter(patient=patient)
        .select_related("attending_doctor__user")
        .order_by("-visit_date")
    )

    if records:
        log_health_record_access(
            actor=actor,
            visit_record_id=records[0].id,
            patient_id=patient.id,
            access_type="READ",
            reason=f"Listed {len(records)} records",
            ip_address=ip_address,
            institution_id=getattr(actor, "institution_id", "campus-main"),
        )
    return records
