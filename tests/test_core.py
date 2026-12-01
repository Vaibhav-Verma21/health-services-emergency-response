"""
tests/test_core.py — Core test suite for CampusHealth platform.
Run with: pytest -v
"""
import pytest
from datetime import date, time, timedelta
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import Client, TestCase
from django.utils import timezone

User = get_user_model()


# ============================================================
# Fixtures
# ============================================================

@pytest.fixture
def institution_id():
    return "campus-main"


@pytest.fixture
def student_user(db, institution_id):
    from accounts.services import create_user_with_profile
    from accounts.models import UserRole
    return create_user_with_profile(
        username="test_student", password="pass1234", email="student@test.com",
        first_name="Test", last_name="Student", role=UserRole.STUDENT_STAFF,
        phone="9000000001", institution_id=institution_id,
    )


@pytest.fixture
def doctor_user(db, institution_id):
    from accounts.services import create_user_with_profile
    from accounts.models import UserRole
    return create_user_with_profile(
        username="test_doctor", password="pass1234", email="doctor@test.com",
        first_name="Test", last_name="Doctor", role=UserRole.MEDICAL_OFFICER,
        institution_id=institution_id,
    )


@pytest.fixture
def admin_user(db, institution_id):
    from accounts.services import create_user_with_profile
    from accounts.models import UserRole
    return create_user_with_profile(
        username="test_admin", password="pass1234", email="admin@test.com",
        first_name="Test", last_name="Admin", role=UserRole.HEALTH_ADMIN,
        institution_id=institution_id,
    )


@pytest.fixture
def responder_user(db, institution_id):
    from accounts.services import create_user_with_profile
    from accounts.models import UserRole
    return create_user_with_profile(
        username="test_responder", password="pass1234", email="resp@test.com",
        first_name="Test", last_name="Responder", role=UserRole.EMERGENCY_RESPONDER,
        institution_id=institution_id,
    )


@pytest.fixture
def dean_user(db, institution_id):
    from accounts.services import create_user_with_profile
    from accounts.models import UserRole
    return create_user_with_profile(
        username="test_dean", password="pass1234", email="dean@test.com",
        first_name="Dean", last_name="Test", role=UserRole.DEAN,
        institution_id=institution_id,
    )


@pytest.fixture
def staff_profile(db, doctor_user, institution_id):
    from staff.models import Staff, StaffType
    return Staff.objects.create(
        institution_id=institution_id, user=doctor_user,
        staff_type=StaffType.MEDICAL_OFFICER,
        department="General Medicine", consultation_room="Room 101",
        is_on_duty=True, is_active=True,
    )


@pytest.fixture
def responder_staff(db, responder_user, institution_id):
    from staff.models import Staff, StaffType
    return Staff.objects.create(
        institution_id=institution_id, user=responder_user,
        staff_type=StaffType.EMERGENCY_RESPONDER,
        department="Emergency", is_on_duty=True, is_active=True,
    )


@pytest.fixture
def availability_slot(db, staff_profile, institution_id):
    from staff.models import AvailabilitySlot
    slot_date = timezone.localdate() + timedelta(days=1)
    return AvailabilitySlot.objects.create(
        institution_id=institution_id, doctor=staff_profile,
        slot_date=slot_date, start_time=time(9, 0), end_time=time(9, 20),
        is_booked=False, is_blocked=False,
    )


@pytest.fixture
def emergency_category(db, institution_id):
    from emergencies.models import EmergencyCategory, EscalationRule
    from accounts.models import UserRole
    cat = EmergencyCategory.objects.create(
        institution_id=institution_id, name="Medical Emergency",
        code="MEDICAL_TEST", default_priority="CRITICAL", is_active=True,
    )
    EscalationRule.objects.create(
        institution_id=institution_id, category=cat, tier=1,
        ack_timeout_seconds=120, target_role=UserRole.EMERGENCY_RESPONDER,
    )
    return cat


@pytest.fixture
def campus_location(db, institution_id):
    from emergencies.models import Location
    return Location.objects.create(
        institution_id=institution_id, name="Library Block", zone="Academic Zone",
        latitude=30.705, longitude=76.717, is_active=True,
    )


# ============================================================
# 1. RBAC & Access Control
# ============================================================

class TestRBAC:

    def test_student_cannot_access_admin_views(self, client, student_user):
        client.force_login(student_user)
        resp = client.get("/accounts/users/")
        # Should redirect to access_denied, not 200
        assert resp.status_code in (302, 403)

    def test_dean_redirected_to_aggregate_dashboard(self, client, dean_user):
        client.force_login(dean_user)
        # Don't follow redirects: Python 3.14 + Django 5.1 has a copy(context) bug.
        # Instead verify the redirect target is the dean analytics URL.
        resp = client.get("/dashboard/")
        assert resp.status_code == 302
        location = resp.get("Location", "")
        assert "dean" in location or "analytics" in location

    def test_unauthenticated_redirects_to_login(self, client):
        resp = client.get("/appointments/")
        assert resp.status_code == 302
        assert "login" in resp["Location"]

    def test_emergency_raise_accessible_without_login(self, client):
        resp = client.get("/emergencies/raise/")
        assert resp.status_code == 200


# ============================================================
# 2. Appointment Booking (FR-M3)
# ============================================================

class TestAppointmentBooking:

    def test_book_appointment_success(self, db, student_user, availability_slot):
        from appointments.services import book_appointment
        appt = book_appointment(patient=student_user, slot_id=availability_slot.id, reason="Headache", actor=student_user)
        assert appt.id is not None
        assert appt.patient == student_user
        availability_slot.refresh_from_db()
        assert availability_slot.is_booked is True

    def test_double_booking_same_slot_prevented(self, db, student_user, availability_slot):
        from appointments.services import book_appointment
        from accounts.services import create_user_with_profile
        from accounts.models import UserRole

        book_appointment(patient=student_user, slot_id=availability_slot.id, actor=student_user)
        student2 = create_user_with_profile(
            username="test_student2", password="pass1234", email="s2@test.com",
            first_name="S2", last_name="User", role=UserRole.STUDENT_STAFF,
            institution_id=student_user.institution_id,
        )
        with pytest.raises(ValidationError, match="no longer available"):
            book_appointment(patient=student2, slot_id=availability_slot.id, actor=student2)

    def test_cannot_book_past_slot(self, db, student_user, staff_profile, institution_id):
        from staff.models import AvailabilitySlot
        from appointments.services import book_appointment
        past_slot = AvailabilitySlot.objects.create(
            institution_id=institution_id, doctor=staff_profile,
            slot_date=timezone.localdate() - timedelta(days=1),
            start_time=time(9, 0), end_time=time(9, 20),
        )
        with pytest.raises(ValidationError, match="past"):
            book_appointment(patient=student_user, slot_id=past_slot.id, actor=student_user)

    def test_cancel_appointment_releases_slot(self, db, student_user, availability_slot):
        from appointments.services import book_appointment, cancel_appointment
        appt = book_appointment(patient=student_user, slot_id=availability_slot.id, actor=student_user)
        cancel_appointment(appointment=appt, actor=student_user, reason="Changed plans")
        availability_slot.refresh_from_db()
        assert availability_slot.is_booked is False

    def test_student_cannot_cancel_other_patients_appointment(self, db, student_user, availability_slot):
        from appointments.services import book_appointment, cancel_appointment
        from accounts.services import create_user_with_profile
        from accounts.models import UserRole

        student2 = create_user_with_profile(
            username="test_other", password="pass1234", email="other@test.com",
            first_name="Other", last_name="Student", role=UserRole.STUDENT_STAFF,
            institution_id=student_user.institution_id,
        )
        appt = book_appointment(patient=student_user, slot_id=availability_slot.id, actor=student_user)
        with pytest.raises(PermissionDenied):
            cancel_appointment(appointment=appt, actor=student2)


# ============================================================
# 3. OPD Queue Management (FR-M4)
# ============================================================

class TestQueueManagement:

    def test_issue_token_success(self, db, student_user, staff_profile, institution_id):
        from queue_management.services import issue_token
        from accounts.services import create_user_with_profile
        from accounts.models import UserRole
        nurse = create_user_with_profile(
            username="nurse_q", password="pass1234", email="nurse_q@test.com",
            first_name="Nurse", last_name="Q", role=UserRole.NURSING_STAFF,
            institution_id=institution_id,
        )
        token = issue_token(patient=student_user, doctor=staff_profile, actor=nurse, institution_id=institution_id)
        assert token.token_number == 1
        assert token.token_code == "OPD-001"

    def test_sequential_tokens_no_duplicates(self, db, student_user, staff_profile, institution_id):
        from queue_management.services import issue_token
        from accounts.models import UserRole
        from accounts.services import create_user_with_profile

        nurse = create_user_with_profile(
            username="nurse_seq", password="pass1234", email="nurse_seq@test.com",
            first_name="N", last_name="S", role=UserRole.NURSING_STAFF,
            institution_id=institution_id,
        )
        t1 = issue_token(patient=student_user, actor=nurse, institution_id=institution_id)
        t2 = issue_token(patient=student_user, actor=nurse, institution_id=institution_id)
        assert t2.token_number == t1.token_number + 1

    def test_kiosk_snapshot_has_no_pii(self, db, student_user, staff_profile, institution_id):
        from queue_management.services import issue_token, get_kiosk_snapshot
        from accounts.models import UserRole
        from accounts.services import create_user_with_profile

        nurse = create_user_with_profile(
            username="nurse_kiosk", password="pass1234", email="nk@test.com",
            first_name="N", last_name="K", role=UserRole.NURSING_STAFF,
            institution_id=institution_id,
        )
        issue_token(patient=student_user, actor=nurse, institution_id=institution_id)
        snapshot = get_kiosk_snapshot(institution_id)
        for entry in snapshot:
            assert "patient" not in entry
            assert "username" not in entry
            assert "phone" not in entry
            assert "email" not in entry


# ============================================================
# 4. Emergency Reporting & Escalation (FR-M5)
# ============================================================

class TestEmergencyReporting:

    def test_raise_incident_auto_assigns_responder(self, db, student_user, emergency_category, campus_location, responder_staff, institution_id):
        from emergencies.services import raise_incident
        inc = raise_incident(
            reporter=student_user, category=emergency_category,
            description="Test emergency", location=campus_location,
            institution_id=institution_id,
        )
        assert inc.id is not None
        assert inc.assigned_to == responder_staff
        assert inc.escalate_at is not None

    def test_raise_incident_requires_location(self, db, student_user, emergency_category, institution_id):
        from emergencies.services import raise_incident
        with pytest.raises(ValidationError):
            raise_incident(
                reporter=student_user, category=emergency_category,
                description="Missing location", institution_id=institution_id,
            )

    def test_idempotent_submission(self, db, student_user, emergency_category, campus_location, institution_id):
        from emergencies.services import raise_incident
        key = "unique-idempotency-key-abc123"
        inc1 = raise_incident(
            reporter=student_user, category=emergency_category,
            description="Idempotent test", location=campus_location,
            idempotency_key=key, institution_id=institution_id,
        )
        inc2 = raise_incident(
            reporter=student_user, category=emergency_category,
            description="Idempotent test", location=campus_location,
            idempotency_key=key, institution_id=institution_id,
        )
        assert inc1.id == inc2.id

    def test_acknowledge_clears_escalate_at(self, db, student_user, emergency_category, campus_location, responder_user, institution_id):
        from emergencies.services import raise_incident, acknowledge_incident
        inc = raise_incident(
            reporter=student_user, category=emergency_category,
            description="Ack test", location=campus_location,
            institution_id=institution_id,
        )
        assert inc.escalate_at is not None
        acknowledged = acknowledge_incident(incident=inc, actor=responder_user)
        assert acknowledged.escalate_at is None

    def test_student_cannot_acknowledge(self, db, student_user, emergency_category, campus_location, institution_id):
        from emergencies.services import raise_incident, acknowledge_incident
        inc = raise_incident(
            reporter=student_user, category=emergency_category,
            description="Student ack test", location=campus_location,
            institution_id=institution_id,
        )
        with pytest.raises(PermissionDenied):
            acknowledge_incident(incident=inc, actor=student_user)

    def test_dean_cannot_view_individual_incident(self, client, dean_user, student_user, emergency_category, campus_location, institution_id):
        from emergencies.services import raise_incident
        inc = raise_incident(
            reporter=student_user, category=emergency_category,
            description="Dean access test", location=campus_location,
            institution_id=institution_id,
        )
        client.force_login(dean_user)
        resp = client.get(f"/emergencies/{inc.id}/")
        assert resp.status_code in (302, 403)


# ============================================================
# 5. Visit Records — Encryption & Access Control (FR-M6)
# ============================================================

class TestVisitRecords:

    def test_medical_officer_can_create_record(self, db, doctor_user, student_user, staff_profile, institution_id):
        from visit_records.services import create_visit_record
        record = create_visit_record(
            actor=doctor_user, patient=student_user,
            form_data={
                "chief_complaint": "Headache",
                "diagnosis": "Tension headache",
                "examination_findings": "Normal BP",
                "treatment_plan": "Paracetamol 500mg",
                "medications_prescribed": "Paracetamol",
                "follow_up_instructions": "Return in 1 week if symptoms persist",
                "doctor_notes": "",
                "is_confidential": False,
            },
            institution_id=institution_id,
        )
        assert record.id is not None
        # Confirm clinical data is encrypted in DB raw value
        from django.db import connection
        with connection.cursor() as cur:
            cur.execute("SELECT chief_complaint FROM visit_records_visitrecord WHERE id = %s", [str(record.id)])
            raw = cur.fetchone()[0]
        assert raw != "Headache"  # Must be ciphertext, not plaintext

    def test_student_can_read_own_records(self, db, doctor_user, student_user, staff_profile, institution_id):
        from visit_records.services import create_visit_record, get_patient_records
        create_visit_record(
            actor=doctor_user, patient=student_user,
            form_data={"chief_complaint": "Fever", "diagnosis": "Viral", "examination_findings": "Normal", "treatment_plan": "Rest", "medications_prescribed": "Paracetamol", "follow_up_instructions": "", "doctor_notes": "", "is_confidential": False},
            institution_id=institution_id,
        )
        records = get_patient_records(actor=student_user, patient=student_user)
        assert len(records) >= 1
        assert records[0].chief_complaint == "Fever"  # Decrypted for the right user

    def test_student_cannot_read_others_records(self, db, doctor_user, student_user, staff_profile, institution_id):
        from visit_records.services import create_visit_record, get_patient_records
        from accounts.services import create_user_with_profile
        from accounts.models import UserRole

        other = create_user_with_profile(
            username="other_student", password="pass1234", email="other_st@test.com",
            first_name="Other", last_name="Student", role=UserRole.STUDENT_STAFF,
            institution_id=institution_id,
        )
        create_visit_record(
            actor=doctor_user, patient=student_user,
            form_data={"chief_complaint": "Cough", "diagnosis": "Cold", "examination_findings": "Normal", "treatment_plan": "Rest", "medications_prescribed": "", "follow_up_instructions": "", "doctor_notes": "", "is_confidential": False},
            institution_id=institution_id,
        )
        with pytest.raises(PermissionDenied):
            get_patient_records(actor=other, patient=student_user)

    def test_dean_cannot_access_visit_records(self, db, doctor_user, student_user, dean_user, staff_profile, institution_id):
        from visit_records.services import create_visit_record, get_patient_records
        create_visit_record(
            actor=doctor_user, patient=student_user,
            form_data={"chief_complaint": "Stomach ache", "diagnosis": "Gastritis", "examination_findings": "Mild tenderness", "treatment_plan": "Antacid", "medications_prescribed": "Omeprazole", "follow_up_instructions": "", "doctor_notes": "", "is_confidential": False},
            institution_id=institution_id,
        )
        with pytest.raises(PermissionDenied):
            get_patient_records(actor=dean_user, patient=student_user)

    def test_system_admin_cannot_access_visit_records(self, db, doctor_user, student_user, staff_profile, institution_id):
        from visit_records.services import create_visit_record, get_patient_records
        from accounts.services import create_user_with_profile
        from accounts.models import UserRole

        sys_admin = create_user_with_profile(
            username="sysadm_test", password="pass1234", email="sa@test.com",
            first_name="Sys", last_name="Admin", role=UserRole.SYSTEM_ADMIN,
            institution_id=institution_id,
        )
        create_visit_record(
            actor=doctor_user, patient=student_user,
            form_data={"chief_complaint": "Allergy", "diagnosis": "Allergic rhinitis", "examination_findings": "Sneezing", "treatment_plan": "Antihistamine", "medications_prescribed": "Cetirizine", "follow_up_instructions": "", "doctor_notes": "", "is_confidential": False},
            institution_id=institution_id,
        )
        with pytest.raises(PermissionDenied):
            get_patient_records(actor=sys_admin, patient=student_user)


# ============================================================
# 6. Audit Logging
# ============================================================

class TestAuditLogging:

    def test_audit_log_created_on_role_change(self, db, admin_user, student_user):
        from accounts.services import update_user_role
        from accounts.models import UserRole
        from audit.models import AuditLog

        update_user_role(target_user=student_user, new_role=UserRole.NURSING_STAFF, actor=admin_user)
        log = AuditLog.objects.filter(action="USER_ROLE_UPDATED", target_id=str(student_user.id)).first()
        assert log is not None
        assert log.metadata["old_role"] == UserRole.STUDENT_STAFF

    def test_audit_log_is_immutable(self, db, admin_user, student_user):
        from audit.services import log_audit_event
        from audit.models import AuditLog

        log = log_audit_event(actor=admin_user, action="TEST_ACTION", target_type="User", target_id=str(student_user.id))
        with pytest.raises(ValueError, match="immutable"):
            log.action = "MODIFIED"
            log.save()

    def test_health_record_access_logged(self, db, doctor_user, student_user, staff_profile, institution_id):
        from visit_records.services import create_visit_record, get_patient_records
        from audit.models import HealthRecordAccessLog

        create_visit_record(
            actor=doctor_user, patient=student_user,
            form_data={"chief_complaint": "X", "diagnosis": "Y", "examination_findings": "Z", "treatment_plan": "W", "medications_prescribed": "", "follow_up_instructions": "", "doctor_notes": "", "is_confidential": False},
            institution_id=institution_id,
        )
        initial_count = HealthRecordAccessLog.objects.count()
        get_patient_records(actor=student_user, patient=student_user)
        assert HealthRecordAccessLog.objects.count() > initial_count


# ============================================================
# 7. Health & Readiness Endpoints
# ============================================================

class TestHealthEndpoints:

    def test_health_endpoint_returns_ok(self, client):
        resp = client.get("/health/")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_readiness_endpoint_returns_ready(self, client):
        resp = client.get("/ready/")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ready"
