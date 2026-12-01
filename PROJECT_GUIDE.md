# CampusHealth — Complete Project Walkthrough & Architecture Guide

> A comprehensive reference covering every module, model, workflow, security control, real-time mechanism, and file in the **CampusHealth** platform (`D:\DjangoProj\campus_health`), designed so you can understand and explain any part of the system.

---

## 1. High-Level Overview & Tech Stack

**CampusHealth** is a college campus healthcare management & emergency response coordination platform built with **Django 5.1**, **PostgreSQL** (with SQLite fallback for local dev), **Django Channels + Redis** (real-time WebSockets), **Celery + Celery Beat** (background jobs & durable SLA escalation), and **Django REST Framework + drf-spectacular** (REST API + Swagger docs).

### Core Stack (`requirements.txt`)
- **Web Framework:** Django `5.1` (`config/wsgi.py`, `config/asgi.py`)
- **API & Docs:** `djangorestframework`, `django-filter`, `drf-spectacular` (`/api/docs/`, `/api/schema/`)
- **Real-Time WebSockets:** `channels`, `channels-redis`, `daphne` (ASGI server)
- **Async Tasks & Scheduler:** `celery`, `redis`
- **Security & Encryption:** `cryptography` (Fernet symmetric field-level encryption), Django RBAC
- **Database Driver:** `psycopg[binary]` (PostgreSQL 16 in `docker-compose.yml`, or SQLite when `USE_SQLITE_FOR_LOCAL_DEV=True`)
- **Static Files & Env:** `whitenoise`, `python-dotenv`
- **Frontend UI:** Bootstrap 5.3, Bootstrap Icons, Pikaday (calendar date picker), custom CSS/JS (`static/css/app.css`, `static/js/app.js`)

---

## 2. Project Directory Structure

```text
campus_health/
├── config/                  # Django project configuration
│   ├── settings/
│   │   ├── base.py          # Core settings (apps, DB, Channels, Celery, DRF, logging)
│   │   ├── dev.py           # Local dev overrides (TESTING flag, console email)
│   │   └── prod.py          # Production security overrides
│   ├── asgi.py              # HTTP + WebSocket routing (ProtocolTypeRouter)
│   ├── celery.py            # Celery app + 30s Beat schedule for escalations
│   ├── urls.py              # Root URL router (Web UI + /api/v1/ + /api/docs/)
│   └── wsgi.py
├── accounts/                # Custom User, Profiles, RBAC, Login & Role Dashboards
├── staff/                   # Doctors/Nurses/Responders, Shifts, Rosters, Leaves, Slots
├── appointments/            # Appointment booking, anti-double-booking, cancel/reschedule
├── queue_management/        # Daily OPD tokens, live queue board, PII-free Kiosk + WS
├── emergencies/             # 2-tap SOS, auto-routing, durable PostgreSQL SLA escalation + WS
├── visit_records/           # Encrypted clinical records (Fernet) + strict access control
├── notifications/           # In-app notifications, SMS mock/webhook, Web Push hooks
├── analytics/               # Aggregate KPIs, Dean de-identified dashboard, /health/, /ready/
├── audit/                   # Immutable AuditLog & HealthRecordAccessLog
├── templates/               # All HTML templates (extends base.html)
├── static/                  # CSS & JS assets
├── tests/                   # Automated pytest suite (tests/test_core.py)
├── seed_data.py             # Demo accounts, staff, slots, locations, categories, incidents
├── docker-compose.yml       # Postgres 16, Redis 7, Web (Daphne), Celery Worker & Beat
└── manage.py
```

---

## 3. Architecture & Request Flow

1. **ASGI Entrypoint (`config/asgi.py`):**
   - HTTP requests go to Django views/DRF APIs.
   - WebSocket connections (`AllowedHostsOriginValidator` + `AuthMiddlewareStack`) route to `queue_management.routing` and `emergencies.routing`.
2. **Service-Layer Pattern:**
   - Business logic lives in each app's `services.py` (not bloated inside views), using `@transaction.atomic` and `select_for_update()` row locks to prevent race conditions.
3. **Multi-Tenant Scope (`institution_id`):**
   - Every core model carries `institution_id` (default `"campus-main"` via `DEFAULT_INSTITUTION_ID`), indexed for institution-level isolation.

---

## 4. Roles & Access Control (RBAC) — `accounts/`

### Custom User Model (`accounts/models.py`)
- Uses `UUIDField` primary keys instead of sequential integers (prevents ID enumeration).
- 7 distinct roles in `UserRole`:
  1. `STUDENT_STAFF` — Students and non-clinical campus staff. Can book appointments, view own queue tokens, raise SOS, view **only their own** visit records and reported incidents.
  2. `MEDICAL_OFFICER` — Doctors. View assigned appointments/queue, manage own schedule (`staff:my_schedule`), create and read clinical visit records.
  3. `NURSING_STAFF` — Nurses. Manage live OPD queue tokens (`issue`, `CALL`, `IN_CONSULTATION`, `COMPLETED`, `SKIPPED`, `CANCELLED`) and walk-in bookings.
  4. `EMERGENCY_RESPONDER` — First responders. Receive auto-routed emergencies in `emergencies:responder_inbox`, acknowledge, update status (`EN_ROUTE`, `ARRIVED`, `RESOLVED`), or reassign.
  5. `HEALTH_ADMIN` — Health Centre Administrator. Manages staff/rosters/slots, emergency categories/locations/escalation rules, users, analytics, and audit logs.
  6. `DEAN` — Dean of Student Welfare. **Strictly aggregate-only** (`analytics:dean_dashboard`). Blocked from individual patient visit records and individual emergency incidents.
  7. `SYSTEM_ADMIN` — Platform IT/governance admin. Manages user accounts/roles (`accounts:user_management`) and views audit logs (`audit:viewer`), **strictly forbidden** from accessing clinical `VisitRecord` data.

### Enforcement (`accounts/permissions.py`)
- `RoleRequiredMixin` (for class-based views) and `@role_required(...)` (for function-based views) enforce server-side role checks.
- `HasRolePermission` enforces `view.allowed_roles` on DRF API endpoints.
- `DashboardRouterView` (`/dashboard/`) automatically routes each logged-in user to their role-specific workspace.

---

## 5. App-by-App Breakdown

### A. `staff/` — Clinicians, Shifts, Rosters & Availability Slots
- **Models (`staff/models.py`):**
  - `Staff`: Links 1-to-1 with `User` (`staff_type`: `MEDICAL_OFFICER`, `NURSING_STAFF`, `EMERGENCY_RESPONDER`), tracks `department`, `designation`, `qualification`, `consultation_room`, `is_on_duty`, `is_active`.
  - `Shift`: Named shifts (`Morning OPD`, `Afternoon OPD`, `Night Duty`) unique per `(institution_id, name)`.
  - `Roster`: Maps a `Staff` member to a `Shift` on a `roster_date` (unique constraint `uniq_staff_roster_shift`).
  - `Leave`: Tracks staff leave with DB `CheckConstraint` (`end_date >= start_date`).
  - `AvailabilitySlot`: 20-minute bookable doctor slots with `UniqueConstraint(doctor, slot_date, start_time)` and `CheckConstraint(end_time > start_time)`.
- **Key Views (`staff/views.py`):**
  - `DoctorDirectoryView` (`/staff/doctors/`): Browse doctors by department and jump straight to booking an open slot.
  - `StaffRosterManageView` (`/staff/manage/`): Health Admin toggles duty status, creates staff profiles, assigns rosters, and bulk-generates availability slots.
  - `MyScheduleView` (`/staff/my-schedule/`): Doctors toggle their own on-duty status and generate slots.

### B. `appointments/` — Scheduling & Anti-Double-Booking
- **Models (`appointments/models.py`):**
  - `Appointment`: Statuses `PENDING`, `CONFIRMED`, `CHECKED_IN`, `COMPLETED`, `CANCELLED`, `NO_SHOW`.
  - **Database-level double-booking protection:** Two partial `UniqueConstraint`s on `ACTIVE_APPOINTMENT_STATUSES`:
    1. `uniq_active_doctor_appointment_slot` (`doctor`, `appointment_date`, `start_time`)
    2. `uniq_active_patient_appointment_slot` (`patient`, `appointment_date`, `start_time`)
- **Service Logic (`appointments/services.py`):**
  - `book_appointment`: Uses `@transaction.atomic` + `AvailabilitySlot.objects.select_for_update()` so two concurrent users cannot book the same slot. Rejects past slots, marks `slot.is_booked = True`, creates a `CONFIRMED` appointment, and sends a notification.
  - `cancel_appointment` / `reschedule_appointment`: Releases the old slot (`is_booked = False`) atomically; enforces that students can only modify their own appointments.
- **UI (`templates/appointments/book.html`):**
  - Uses a **Doctor & Department** dropdown, a **Pikaday** calendar date picker (disabling dates with no open slots for the chosen doctor), and a **Picktime-style** time-slot grid synced to `slot_id`.

### C. `queue_management/` — Live OPD Queue & Public Kiosk
- **Models (`queue_management/models.py`):**
  - `QueueToken`: Daily sequential tokens (`OPD-001`, `OPD-002`, ...) with `UniqueConstraint(institution_id, token_date, token_number)` and timestamps (`called_at`, `started_at`, `completed_at`).
- **Concurrency & Real-Time (`queue_management/services.py`, `consumers.py`):**
  - `issue_token`: Uses `select_for_update()` on today's tokens to safely compute `Max("token_number") + 1`.
  - `transition_token`: Updates status (`CALLED`, `IN_CONSULTATION`, `COMPLETED`, `SKIPPED`, `CANCELLED`), notifies the patient when `CALLED`, and broadcasts via Channels.
  - `QueueConsumer` (`ws/...`): Pushes live snapshots to `opd_queue_<institution_id>`.
  - **Privacy-by-Design Kiosk (`get_kiosk_snapshot` at `/queue/kiosk/`):** Public display shows only `token_code`, `status_display`, `room`, and `department` — **never** patient names, phone numbers, or emails.

### D. `emergencies/` — 2-Tap SOS & Durable SLA Escalation
- **Models (`emergencies/models.py`):**
  - `Location`: Campus buildings/landmarks with optional GPS coordinates (fallback when browser GPS is unavailable).
  - `EmergencyCategory` & `EscalationRule`: Configurable categories (`CRITICAL`/`HIGH`/`MEDIUM`) and per-tier `ack_timeout_seconds` + `target_role`.
  - `Incident`: Tracks `reference_code` (`EMG-YYYYMMDD-XXXXXX`), `idempotency_key` (prevents duplicate submissions on double-tap/retries), `current_tier`, `escalate_at` (stored durably in DB), `sla_breached`, and lifecycle timestamps (`raised_at`, `assigned_at`, `acknowledged_at`, `en_route_at`, `arrived_at`, `resolved_at`).
- **Workflow (`emergencies/services.py`):**
  - `raise_incident`: Accessible even without login (`RaiseEmergencyView` at `/emergencies/raise/`). Validates uploaded attachments by size (`MAX_UPLOAD_SIZE_MB`) and **magic bytes** (`JPEG`, `PNG`, `PDF` signatures). Auto-routes to the on-duty `EMERGENCY_RESPONDER` with the fewest active incidents and sets `escalate_at = now + timeout`.
  - `acknowledge_incident`: Clears `escalate_at = None` so pending escalation stops.
  - **Durable Escalation Sweeper (`emergencies/tasks.py` + `config/celery.py`):** Celery Beat runs `sweep_overdue_escalations` every **30 seconds**, calling `process_overdue_escalations()` which uses `select_for_update(skip_locked=True)` to find unacknowledged incidents past `escalate_at`, advances `current_tier`, marks `sla_breached = True`, notifies the next tier's target role, and broadcasts over `EmergencyConsumer`. Because deadlines live in the database, escalations survive Redis/Celery/app restarts.

### E. `visit_records/` — Field-Level Encrypted Clinical Records
- **Encryption (`visit_records/encryption.py`):**
  - `EncryptedTextField` subclasses `models.TextField` and transparently encrypts on write (`get_prep_value`) and decrypts on read (`from_db_value`) using **Fernet** (`cryptography.fernet.Fernet`) with `FIELD_ENCRYPTION_KEY`.
  - Plaintext clinical notes (`chief_complaint`, `history_of_present_illness`, `examination_findings`, `diagnosis`, `treatment_plan`, `medications_prescribed`, `follow_up_instructions`, `doctor_notes`) never touch the database unencrypted when `FIELD_ENCRYPTION_KEY` is configured.
- **Strict Access & Audit (`visit_records/models.py`, `services.py`):**
  - Only the patient (own records) and attending `MEDICAL_OFFICER` can read records. `DEAN` and `SYSTEM_ADMIN` are explicitly denied.
  - Every create and read writes an entry to `audit.HealthRecordAccessLog` with actor, role, IP address, and access type.

### F. `notifications/` — Multi-Channel Alerts
- **Models (`notifications/models.py`):** Stores in-app `Notification` records (`APPOINTMENT`, `QUEUE`, `EMERGENCY`, `SYSTEM`) with `is_read`, `delivered_sms`, `delivered_push`.
- **Context Processor (`notifications/context_processors.py`):** Injects `unread_notification_count` into the navbar badge on every page.
- **Delivery (`notifications/services.py`):** Supports SMS (`mock`, `webhook`, or `twilio` config) and Web Push (`pywebpush` with VAPID keys when `WEB_PUSH_ENABLED=True`).

### G. `analytics/` & `audit/` — Governance, KPIs & Health Probes
- **Analytics (`analytics/views.py`, `queries.py`):**
  - `HealthAdminAnalyticsView` (`/analytics/`) and `DeanDashboardView` (`/analytics/dean/`) compute KPIs (appointments total/completed/cancelled, active incidents, SLA breaches, average ack time, tokens today, avg wait minutes, on-duty staff) and daily trends without exposing individual patient data.
  - `HealthCheckView` (`/health/`) returns `200 OK` liveness; `ReadinessCheckView` (`/ready/`) verifies DB connectivity (`SELECT 1`).
- **Immutable Audit Logs (`audit/models.py`):**
  - Both `AuditLog` (role changes, admin actions) and `HealthRecordAccessLog` override `save()` and `delete()` to raise `ValueError` on any update or deletion attempt, ensuring append-only immutability.

---

## 6. How to Run, Seed & Test

### Run Locally (SQLite Mode)
```powershell
cd D:\DjangoProj\campus_health
.\.venv\Scripts\activate
$env:USE_SQLITE_FOR_LOCAL_DEV="True"
python manage.py migrate
python seed_data.py
daphne -b 127.0.0.1 -p 8000 config.asgi:application
```

### Run Full Stack (Docker: PostgreSQL 16 + Redis 7 + Daphne + Celery)
```powershell
docker-compose up -d
```
*(In `docker-compose.yml`, `postgres:16-alpine` runs on port `5432` and `redis:7-alpine` on port `6379`, alongside `web`, `celery_worker`, and `celery_beat`.)*

### Demo Accounts (`seed_data.py`)
| Role | Username | Password |
|---|---|---|
| Health Admin (Superuser) | `admin` | `admin123` |
| Health Admin | `healthadmin` | `admin@2024` |
| System Admin | `sysadmin` | `admin@2024` |
| Dean | `dean` | `dean@2024` |
| Medical Officer | `dr_patel` | `doctor@2024` |
| Nursing Staff | `nurse_kavya` | `nurse@2024` |
| Emergency Responder | `responder1` | `resp@2024` |
| Student / Staff | `vaibhav` | `student@2024` |

### Key URLs to Demo
- **Home / SOS:** `/` and `/emergencies/raise/`
- **Login & Role Dashboard:** `/accounts/login/` → `/dashboard/`
- **Book Appointment (Pikaday + Picktime):** `/appointments/book/`
- **Live OPD Queue & Public Kiosk:** `/queue/` and `/queue/kiosk/`
- **Emergency Responder Inbox:** `/emergencies/inbox/`
- **Clinical Visit Records (Encrypted):** `/records/`
- **Analytics & Dean Dashboard:** `/analytics/` and `/analytics/dean/`
- **Audit Logs & User Management:** `/audit/` and `/accounts/users/`
- **Swagger API Docs:** `/api/docs/`
