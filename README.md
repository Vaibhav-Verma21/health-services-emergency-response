# Campus Health Services & Emergency Response Coordination Platform

**Course:** INT253 — Web Development in Python using Django | CA3  
**Team:** Vaibhav Verma (12305069) · Dhiraj Kumar (12306281) · Manvendra Pratap Singh (12307365)

> For a complete module-by-module architecture & code walkthrough, see [PROJECT_GUIDE.md](PROJECT_GUIDE.md).

---

## Overview

A campus healthcare management and emergency response coordination platform built with **Django 5.1 + PostgreSQL 16** (with a zero-config SQLite fallback for local development). It provides role-scoped dashboards for 7 user types, Pikaday + Picktime appointment booking, real-time OPD queue tracking via WebSockets, durable 2-minute emergency escalation, field-level encryption on clinical records, and an immutable dual-track audit log.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Backend Framework | Django 5.1 (Python 3.12+) |
| Database | PostgreSQL 16 (`psycopg3`) / SQLite (local dev mode) |
| Real-time (WebSockets) | Django Channels 4 + Daphne + Redis |
| Async Task Queue | Celery 5 + Redis |
| REST API | Django REST Framework + `drf-spectacular` (OpenAPI 3 / Swagger) |
| Clinical Encryption | Fernet (`cryptography`) — field-level encryption |
| Container Orchestration | Docker Compose |
| Static Files | WhiteNoise |
| Testing | `pytest-django` |

---

## Module Map

| Module | App | Key Features |
|---|---|---|
| M1 — RBAC & Accounts | `accounts` | 7 roles, UUID PKs, institution scoping, role-based dashboard routing |
| M2 — Audit & Compliance | `audit` | Immutable `AuditLog` + `HealthRecordAccessLog`, Dean/SysAdmin blocked from patient records |
| M3 — Staff & Roster | `staff` | Staff profiles, shifts, roster, leave, 20-min availability slot generation |
| M4 — Appointments | `appointments` | `SELECT FOR UPDATE` double-booking prevention, Pikaday + Picktime booking UI, reschedule/cancel |
| M5 — OPD Queue | `queue_management` | Daily sequential tokens, WebSocket live updates, PII-free public kiosk |
| M6 — Emergency Response | `emergencies` | 2-tap SOS, idempotent reporting, GPS + landmark fallback, magic-byte file validation, durable Celery Beat escalation |
| M7 — Visit Records | `visit_records` | Fernet field-level encryption on all clinical fields, strict role access |
| M8 — Notifications | `notifications` | In-app bell badge, Web Push (VAPID), SMS mock/webhook |
| M9 — Analytics | `analytics` | De-identified KPIs, Health Admin + Dean aggregate-only dashboards, `/health/`, `/ready/` |

---

## Quick Start & Direct Database Seeding (Windows & macOS)

### Option 1: Fastest Local Setup (SQLite — No Docker/Postgres Required)

Ideal for running and testing immediately on another **Windows** or **macOS** machine.

#### Windows (PowerShell)
```powershell
git clone https://github.com/Vaibhav-Verma21/health-services-emergency-response.git
cd health-services-emergency-response

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env

# Enable SQLite local dev mode, migrate, and seed demo data directly
$env:USE_SQLITE_FOR_LOCAL_DEV = "True"
python manage.py migrate
python seed_data.py

# Run server (with WebSockets via Daphne)
daphne -b 127.0.0.1 -p 8000 config.asgi:application
```

#### macOS / Linux (`zsh` / `bash`)
```bash
git clone https://github.com/Vaibhav-Verma21/health-services-emergency-response.git
cd health-services-emergency-response

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Enable SQLite local dev mode, migrate, and seed demo data directly
export USE_SQLITE_FOR_LOCAL_DEV=True
python manage.py migrate
python seed_data.py

# Run server (with WebSockets via Daphne)
daphne -b 127.0.0.1 -p 8000 config.asgi:application
```

> **Note:** On HTTP-only dev without WebSockets, you can also run `python manage.py runserver`.

---

### Option 2: PostgreSQL + Redis Setup (Local or Docker)

#### A. Using Docker Compose (Recommended for Postgres 16 + Redis 7 on Windows & macOS)
```bash
# Copy environment file and set POSTGRES_PASSWORD + DJANGO_SECRET_KEY
cp .env.example .env        # PowerShell: copy .env.example .env

# Start Postgres and Redis containers
docker-compose up -d postgres redis

# Apply migrations & directly seed PostgreSQL
python manage.py migrate
python seed_data.py

# Start ASGI server
daphne -b 127.0.0.1 -p 8000 config.asgi:application
```

Or run the **entire stack** (`postgres`, `redis`, `web`, `celery_worker`, `celery_beat`) in Docker:
```bash
docker-compose up --build
# In another terminal, seed the running web container's database:
docker-compose exec web python seed_data.py
```

#### B. Using a Local PostgreSQL Installation (Windows / macOS)
1. Ensure PostgreSQL is running on port `5432` and create the database & user matching `.env`:
   ```sql
   CREATE USER campus_health_user WITH PASSWORD 'change-me-in-local-env';
   CREATE DATABASE campus_health OWNER campus_health_user;
   ```
2. Update `POSTGRES_PASSWORD` and `DATABASE_URL` in `.env` (make sure `USE_SQLITE_FOR_LOCAL_DEV` is **not** set to `True`).
3. Run migrations and direct database seeding:
   ```bash
   python manage.py migrate
   python seed_data.py
   ```

---

### Direct Database Seeding Details (`seed_data.py`)

`seed_data.py` is **idempotent** (`get_or_create`) — it is safe to run on a fresh database on any Windows, macOS, or Linux machine and populates:
- **20 Demo Accounts** across all 7 roles (`sysadmin`, `healthadmin`, `dean`, 3 doctors, 2 nurses, 2 emergency responders, 10 students)
- **3 Shifts** (`Morning OPD`, `Afternoon OPD`, `Night Duty`)
- **20-minute Availability Slots** for the next 7 days for all doctors
- **6 Emergency Categories**, **8 Campus Locations**, and **Escalation Rules**
- **Sample Appointments** and **Sample Emergency Incidents**

Optional: create an additional Django superuser at any time:
```bash
python manage.py createsuperuser
```

---

### Celery Worker & Beat (Optional for Background Escalations)
In separate terminals (with Redis running):
```bash
celery -A config worker --loglevel=info
celery -A config beat --loglevel=info
```

### API Documentation & Health Checks
- **Swagger UI:** `http://127.0.0.1:8000/api/docs/`
- **Health / Readiness:** `/health/` and `/ready/`

---

## Default Demo Credentials

| Role | Username | Password | Access |
|---|---|---|---|
| System Admin | `sysadmin` | `admin@2024` | User management, audit logs, Django admin |
| Health Admin | `healthadmin` | `admin@2024` | Staff roster, emergency config, analytics, users |
| Dean | `dean` | `dean@2024` | Aggregate statistics only — no individual records |
| Medical Officer | `dr_patel` | `doctor@2024` | Appointments, OPD queue, encrypted visit records |
| Nursing Staff | `nurse_kavya` | `nurse@2024` | Queue management, appointment check-in |
| Emergency Responder | `responder1` | `resp@2024` | Emergency inbox, acknowledge/update incidents |
| Student | `vaibhav` | `student@2024` | Book appointments, queue tokens, raise SOS, own records |

---

## Key Design Decisions

- **Double-Booking Prevention:** `SELECT FOR UPDATE` row-level locking in `appointments/services.py` combined with partial `UniqueConstraint`s on `(doctor, appointment_date, start_time)` and `(patient, appointment_date, start_time)` for active statuses.
- **Durable Emergency Escalation:** Escalation deadlines are stored in PostgreSQL (`escalate_at`). Celery Beat sweeps every 30s using `SELECT FOR UPDATE SKIP LOCKED`, surviving app/Redis/worker restarts.
- **Field-Level Encryption:** `VisitRecord` clinical fields use `EncryptedTextField` backed by Fernet (`FIELD_ENCRYPTION_KEY`).
- **PII Separation:** `/queue/kiosk/` and `/api/v1/queue/status/` expose zero patient PII; `DEAN` and `SYSTEM_ADMIN` are blocked from individual clinical records.
- **Immutable Audit Logs:** `AuditLog` and `HealthRecordAccessLog` reject updates and deletes at the model layer.
