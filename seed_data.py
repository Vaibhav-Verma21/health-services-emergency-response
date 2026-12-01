"""
seed_data.py — Populate the campus_health database with realistic demo data.

Usage (from D:\\DjangoProj\\campus_health):
    python manage.py shell < seed_data.py
OR:
    python seed_data.py   (if DJANGO_SETTINGS_MODULE is set)

Creates:
  - 1 System Admin, 1 Health Admin, 1 Dean
  - 3 Medical Officers + Staff profiles, 2 Nurses, 2 Emergency Responders
  - 10 Student accounts
  - Shifts, rosters, availability slots (20-min slots, today + next 7 days)
  - Emergency categories, campus locations, escalation rules
  - Sample appointments (confirmed, completed, cancelled)
  - Sample emergency incidents (various statuses)
"""
import os
import django
from datetime import date, time, timedelta

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
django.setup()

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from accounts.models import UserRole, UserProfile
from staff.models import Staff, Shift, Roster, AvailabilitySlot, StaffType, Leave
from emergencies.models import EmergencyCategory, EscalationRule, Location, Incident, IncidentStatus
from appointments.models import Appointment, AppointmentStatus

User = get_user_model()
TODAY = timezone.localdate()
INSTITUTION = "campus-main"


def _user(username, password, role, first, last, email, phone=""):
    u, created = User.objects.get_or_create(username=username, defaults={
        "email": email, "first_name": first, "last_name": last,
        "role": role, "institution_id": INSTITUTION, "phone": phone,
    })
    if created:
        u.set_password(password)
        u.save()
        UserProfile.objects.get_or_create(user=u, defaults={"institution_id": INSTITUTION})
        print(f"  [CREATED] {role} user: {username} / {password}")
    return u


def _staff(user, staff_type, department, designation="", room=""):
    s, created = Staff.objects.get_or_create(user=user, defaults={
        "institution_id": INSTITUTION,
        "staff_type": staff_type,
        "department": department,
        "designation": designation,
        "consultation_room": room,
        "is_on_duty": True,
        "is_active": True,
    })
    return s


def seed_users():
    print("\n[1] Users & Staff Profiles")
    # Admin roles
    _user("sysadmin", "admin@2024", UserRole.SYSTEM_ADMIN, "System", "Administrator", "sysadmin@campus.edu")
    _user("healthadmin", "admin@2024", UserRole.HEALTH_ADMIN, "Priya", "Sharma", "priya.sharma@campus.edu", "9876543210")
    _user("dean", "dean@2024", UserRole.DEAN, "Prof. R.K.", "Verma", "dean@campus.edu")

    # Medical Officers
    dr_patel = _user("dr_patel", "doctor@2024", UserRole.MEDICAL_OFFICER, "Dr. Anand", "Patel", "anand.patel@campus.edu", "9876543211")
    dr_singh = _user("dr_singh", "doctor@2024", UserRole.MEDICAL_OFFICER, "Dr. Preethi", "Singh", "preethi.singh@campus.edu", "9876543212")
    dr_ali   = _user("dr_ali",   "doctor@2024", UserRole.MEDICAL_OFFICER, "Dr. Farhan", "Ali",   "farhan.ali@campus.edu",   "9876543213")

    _staff(dr_patel, StaffType.MEDICAL_OFFICER, "General Medicine", "MBBS, MD", "Room 101")
    _staff(dr_singh, StaffType.MEDICAL_OFFICER, "Orthopedics",      "MBBS, MS", "Room 102")
    _staff(dr_ali,   StaffType.MEDICAL_OFFICER, "Psychiatry",       "MBBS, DPM", "Room 103")

    # Nursing Staff
    nurse1 = _user("nurse_kavya", "nurse@2024", UserRole.NURSING_STAFF, "Kavya", "Reddy", "kavya.reddy@campus.edu")
    nurse2 = _user("nurse_james", "nurse@2024", UserRole.NURSING_STAFF, "James", "Kumar", "james.kumar@campus.edu")
    _staff(nurse1, StaffType.NURSING_STAFF, "OPD")
    _staff(nurse2, StaffType.NURSING_STAFF, "Emergency")

    # Emergency Responders
    resp1 = _user("responder1", "resp@2024", UserRole.EMERGENCY_RESPONDER, "Rajan", "Nair",  "rajan.nair@campus.edu",  "9000000001")
    resp2 = _user("responder2", "resp@2024", UserRole.EMERGENCY_RESPONDER, "Meera", "Iyer",  "meera.iyer@campus.edu",  "9000000002")
    _staff(resp1, StaffType.EMERGENCY_RESPONDER, "Emergency Response", "First Responder")
    _staff(resp2, StaffType.EMERGENCY_RESPONDER, "Emergency Response", "First Responder")

    # Students
    student_names = [
        ("vaibhav", "student@2024", "Vaibhav", "Verma", "vaibhav.v@campus.edu", "9111111111"),
        ("dhiraj",  "student@2024", "Dhiraj",  "Kumar", "dhiraj.k@campus.edu",  "9111111112"),
        ("manvendra","student@2024","Manvendra","Singh", "manvendra.s@campus.edu","9111111113"),
        ("ananya",  "student@2024", "Ananya",  "Nair",  "ananya.n@campus.edu",  "9111111114"),
        ("rohan",   "student@2024", "Rohan",   "Mehta", "rohan.m@campus.edu",   "9111111115"),
        ("pooja",   "student@2024", "Pooja",   "Gupta", "pooja.g@campus.edu",   "9111111116"),
        ("arjun",   "student@2024", "Arjun",   "Das",   "arjun.d@campus.edu",   "9111111117"),
        ("shruti",  "student@2024", "Shruti",  "Rao",   "shruti.r@campus.edu",  "9111111118"),
        ("karan",   "student@2024", "Karan",   "Patel", "karan.p@campus.edu",   "9111111119"),
        ("divya",   "student@2024", "Divya",   "Sharma","divya.s@campus.edu",   "9111111120"),
    ]
    for args in student_names:
        _user(args[0], args[1], UserRole.STUDENT_STAFF, args[2], args[3], args[4], args[5])


def seed_shifts():
    print("\n[2] Shifts")
    shifts_data = [
        ("Morning OPD", time(8, 0), time(14, 0)),
        ("Afternoon OPD", time(14, 0), time(20, 0)),
        ("Night Duty", time(20, 0), time(8, 0)),
    ]
    for name, start, end in shifts_data:
        s, created = Shift.objects.get_or_create(
            institution_id=INSTITUTION, name=name,
            defaults={"start_time": start, "end_time": end},
        )
        if created:
            print(f"  [CREATED] Shift: {name}")
    return Shift.objects.filter(institution_id=INSTITUTION)


def seed_availability_slots(shifts):
    print("\n[3] Availability Slots (7 days)")
    morning = shifts.filter(name="Morning OPD").first()
    if not morning:
        return
    doctors = Staff.objects.filter(staff_type=StaffType.MEDICAL_OFFICER, institution_id=INSTITUTION)
    for doctor in doctors:
        for day_offset in range(8):
            slot_date = TODAY + timedelta(days=day_offset)
            if slot_date.weekday() >= 6:  # skip Sunday
                continue
            from staff.services import generate_availability_slots
            slots = generate_availability_slots(
                doctor=doctor,
                slot_date=slot_date,
                start_time=time(9, 0),
                end_time=time(13, 0),
                duration_minutes=20,
            )
            if slots:
                print(f"  [CREATED] {len(slots)} slots for {doctor.user.username} on {slot_date}")


def seed_emergency_config():
    print("\n[4] Emergency Categories, Locations, Escalation Rules")
    cats = [
        ("Medical Emergency", "MEDICAL", "CRITICAL"),
        ("Fire", "FIRE", "CRITICAL"),
        ("Mental Health Crisis", "MENTAL", "HIGH"),
        ("Accident/Injury", "INJURY", "HIGH"),
        ("Security Incident", "SECURITY", "HIGH"),
        ("Cardiac Arrest", "CARDIAC", "CRITICAL"),
    ]
    for name, code, priority in cats:
        c, created = EmergencyCategory.objects.get_or_create(
            institution_id=INSTITUTION, code=code,
            defaults={"name": name, "default_priority": priority, "is_active": True},
        )
        if created:
            print(f"  [CREATED] Category: {name}")
            # Tier 1: Responder 2 min, Tier 2: Health Admin 5 min
            EscalationRule.objects.get_or_create(
                institution_id=INSTITUTION, category=c, tier=1,
                defaults={"ack_timeout_seconds": 120, "target_role": UserRole.EMERGENCY_RESPONDER},
            )
            EscalationRule.objects.get_or_create(
                institution_id=INSTITUTION, category=c, tier=2,
                defaults={"ack_timeout_seconds": 300, "target_role": UserRole.HEALTH_ADMIN},
            )

    locs = [
        ("Main Academic Block", "Academic Zone", 30.7049, 76.7174),
        ("Boys Hostel A", "Residential Zone", 30.7055, 76.7180),
        ("Girls Hostel B", "Residential Zone", 30.7045, 76.7168),
        ("Sports Complex", "Recreation Zone", 30.7060, 76.7190),
        ("Canteen & Food Court", "Central Campus", 30.7050, 76.7175),
        ("Library Block", "Academic Zone", 30.7047, 76.7172),
        ("Health Centre", "Central Campus", 30.7052, 76.7176),
        ("Campus Gate", "Security Zone", 30.7035, 76.7165),
    ]
    for name, zone, lat, lon in locs:
        loc, created = Location.objects.get_or_create(
            institution_id=INSTITUTION, name=name,
            defaults={"zone": zone, "latitude": lat, "longitude": lon, "is_active": True},
        )
        if created:
            print(f"  [CREATED] Location: {name}")


def seed_appointments():
    print("\n[5] Sample Appointments")
    students = User.objects.filter(role=UserRole.STUDENT_STAFF, institution_id=INSTITUTION)
    doctors = Staff.objects.filter(staff_type=StaffType.MEDICAL_OFFICER, institution_id=INSTITUTION)
    slots = AvailabilitySlot.objects.filter(
        is_booked=False, is_blocked=False,
        slot_date__gte=TODAY,
    ).select_related("doctor")[:8]

    for i, slot in enumerate(slots):
        student = students[i % students.count()]
        try:
            from appointments.services import book_appointment
            appt = book_appointment(patient=student, slot_id=slot.id, reason="Demo appointment", actor=student)
            print(f"  [CREATED] Appointment {appt.reference_code}: {student.username} → {slot.doctor.user.username}")
        except Exception as exc:
            print(f"  [SKIP] {exc}")


def seed_incidents():
    print("\n[6] Sample Emergency Incidents")
    reporter = User.objects.filter(role=UserRole.STUDENT_STAFF).first()
    loc = Location.objects.filter(institution_id=INSTITUTION).first()
    cat_medical = EmergencyCategory.objects.filter(code="MEDICAL").first()
    cat_injury  = EmergencyCategory.objects.filter(code="INJURY").first()
    if not reporter or not cat_medical:
        print("  [SKIP] Missing users or categories")
        return
    try:
        from emergencies.services import raise_incident
        inc1 = raise_incident(
            reporter=reporter, category=cat_medical,
            description="Student collapsed near library, unresponsive.",
            location=loc, institution_id=INSTITUTION,
        )
        print(f"  [CREATED] Incident {inc1.reference_code}")
    except Exception as exc:
        print(f"  [SKIP] {exc}")

    if cat_injury:
        try:
            from emergencies.services import raise_incident
            inc2 = raise_incident(
                reporter=reporter, category=cat_injury,
                description="Broken wrist from fall at sports complex.",
                manual_location_note="Sports Complex Ground",
                institution_id=INSTITUTION,
            )
            print(f"  [CREATED] Incident {inc2.reference_code}")
        except Exception as exc:
            print(f"  [SKIP] {exc}")


if __name__ == "__main__" or __name__ == "django.core.management.commands.shell":
    print("=" * 60)
    print(" CampusHealth Seed Data Script")
    print("=" * 60)
    with transaction.atomic():
        seed_users()
        shifts = seed_shifts()
        seed_availability_slots(shifts)
        seed_emergency_config()
        seed_appointments()
        seed_incidents()
    print("\n✅ Seed complete! All demo data created.")
    print("\nDefault credentials:")
    print("  sysadmin   / admin@2024  — System Admin")
    print("  healthadmin/ admin@2024  — Health Admin")
    print("  dean       / dean@2024   — Dean (aggregate stats only)")
    print("  dr_patel   / doctor@2024 — Medical Officer")
    print("  nurse_kavya/ nurse@2024  — Nursing Staff")
    print("  responder1 / resp@2024   — Emergency Responder")
    print("  vaibhav    / student@2024— Student")
