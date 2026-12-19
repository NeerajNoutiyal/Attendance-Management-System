# About AttendFlow

AttendFlow is a Flask and SQLite attendance management application designed around basic Total Quality Management practices.

## Purpose
- Maintain student and staff records.
- Organize departments, courses, semesters, subjects and faculty allocations.
- Record attendance by dated subject session.
- Give students visibility into their own attendance and a formal correction-request path.
- Give reviewers reports, shortage indicators and an audit trail.
- Track improvement activities through FMEA, PDCA and common TQM tool records.

## Technology
- Python and Flask web application.
- SQLite relational database with foreign-key enforcement.
- Werkzeug password hashing.
- HTML templates and responsive CSS.
- Android WebView wrapper retained in `android-app/`.

## TQM concepts represented
- VOC: Voice of Customer.
- CTQ: Critical to Quality.
- SIPOC: Supplier, Input, Process, Output, Customer.
- Fishbone: cause-and-effect analysis.
- Poka-Yoke: mistake-proofing controls.
- Pareto-style event frequency summary from audit actions.
- FMEA: failure mode, effect, severity, occurrence and detection with RPN.
- PDCA: Plan, Do, Check and Act improvement cycle.

The application provides registers and operational indicators; it does not automatically perform a full statistical quality study or validate the correctness of attendance captured by users.
