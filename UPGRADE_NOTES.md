# AttendFlow integrated upgrade

This package extends the uploaded Flask/SQLite project in place. It retains the project identity, Android wrapper files, help/about assets and core student/attendance concepts, while replacing the earlier incomplete dashboard routes with a consistent role-based workflow.

## Included
- Admin, Faculty, Student, HOD and Management authentication.
- Password hashes for student and staff accounts.
- Student master with manual creation and CSV import.
- Department/course/semester/subject setup and faculty subject/section allocation.
- Subject attendance sessions with date, section, lecture topic and attendance entry.
- Student correction requests and Admin/HOD decision workflow.
- Shortage list below 75%, daily summaries and CSV export.
- Audit history, FMEA risk register and PDCA improvement register.
- Additive SQLite initialization/migrations; no application migration drops existing records.
- Updated tests, README and deployment notes.

## Upgrade steps
1. Back up the current `attendance.db` outside the repository.
2. Replace the project source with this package. Keep your actual `.env` and Codespaces/Render secrets outside the ZIP.
3. Install dependencies and run tests.
4. Start the Flask application and configure academic masters before creating attendance sessions.
5. Test each role with temporary accounts before deployment.

## Compatibility note
The Phase 1 schema had a unique `(student_id,date)` attendance constraint. This upgrade does not rebuild that legacy table automatically because it is referenced by correction history. Existing data is preserved, but a migrated Phase 1 database continues to permit only one attendance entry per student/date. Fresh databases created by this package use session-aware uniqueness.

## Production warning
Configure `FLASK_SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, and a persistent `ATTENDFLOW_DB` path. Use persistent storage for SQLite or migrate to a managed database. Do not commit credentials or database files.

The Android WebView URL in `MainActivity.java` is set to the previously shared Render deployment URL. Change it to the final production URL if your deployment address changes, then rebuild the Android app.
