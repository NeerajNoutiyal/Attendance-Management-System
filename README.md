# AttendFlow — TQM Attendance Management System

AttendFlow is an existing Flask + SQLite college attendance application upgraded with role-based access, academic setup, subject allocations, attendance sessions, correction approvals, shortage reporting and basic TQM registers.

## Roles

- **Admin:** manage students, staff accounts, departments, courses, semesters, subjects, faculty allocations, sessions, reports and TQM registers.
- **Faculty:** create sessions only for allocated subjects/sections and record attendance for students in that section.
- **Student:** view personal attendance and submit correction requests with a reason.
- **HOD:** review correction requests and view institutional reports.
- **Management:** view institution-level summaries, shortages and reports.

## Modules included

1. Student master and CSV bulk import (`name,roll_no,course` required; `section,password` optional).
2. Staff master and role-based login with password hashing.
3. Academic structure: departments, courses, semesters, subjects and faculty/subject/section allocation.
4. Session-based attendance with date, time, topic, section and duplicate protection.
5. Correction request workflow: student request → Admin/HOD review → decision and audit trail.
6. Attendance percentage and below-75% shortage list.
7. CSV attendance export and daily summary.
8. Audit trail for core changes.
9. TQM FMEA risk register with RPN = Severity × Occurrence × Detection.
10. PDCA improvement register (Plan, Do, Check, Act).

## Run locally / Codespaces

```bash
python -m pip install -r requirements.txt
export FLASK_SECRET_KEY='replace-with-a-long-random-secret'
export ADMIN_USERNAME='admin'
export ADMIN_PASSWORD_HASH="$(python -c 'from werkzeug.security import generate_password_hash; print(generate_password_hash("ChangeThisAdmin@123"))')"
python -m flask --app app run --host 0.0.0.0 --port 5000
```

Open forwarded port **5000**. Admin signs in using the configured username and password. Set a unique secret and strong admin password before deployment. The built-in local fallback secret is for development only.

## Suggested setup order

1. Sign in as Admin.
2. Create a department (e.g. Computer Science).
3. Create a course (e.g. B.Tech CSE).
4. Create a semester and subjects (unique subject codes).
5. Create Faculty accounts and allocate subjects + section.
6. Add students manually or import CSV.
7. Faculty creates a dated session for their allocated subject/section.
8. Record attendance using the created session ID.
9. Students sign in with roll number and initial password to view records / request corrections.
10. Admin or HOD reviews corrections. Admin records FMEA and PDCA items under TQM & Reports.

## CSV student import

Download the CSV template from the Admin dashboard. Required headers:

```csv
name,roll_no,course,section,password
Rahul Sharma,AU001,B.Tech CSE,A,Student@123
```

The `password` column is required for bulk import and must contain at least 8 characters. Use temporary passwords and distribute them securely.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Database and deployment safety

- Database path defaults to `attendance.db` beside `app.py`; set `ATTENDFLOW_DB` to a persistent mounted path in production.
- Back up the database before upgrades. Migrations are additive and do not drop existing tables or rows.
- The Phase 1 attendance uniqueness constraint is migrated to `(student_id,date,session_id)` while preserving attendance IDs and rows so correction history remains linked. Back up before migration.
- Render's ordinary ephemeral filesystem is not suitable for persistent SQLite records. Configure a persistent disk or use a managed database before relying on production data.
- Never commit `attendance.db`, `.env`, secret keys, passwords or hashes to GitHub.
- HTTPS must be enabled before setting `COOKIE_SECURE=1`.

## Current scope / limitations

This is a functional integrated baseline, not a fully audited enterprise SIS. It includes timetable validation for overlapping faculty, room and section schedules. It does not include email/SMS notifications, biometric/QR attendance, self-service password reset, PDF export, a full department-scoped HOD permission matrix, or historical baseline/control-chart statistical process control. The 75% shortage threshold is a configurable policy assumption currently represented as a fixed threshold in reports. KPI values reflect data actually entered; they are not independently verified attendance truth.
