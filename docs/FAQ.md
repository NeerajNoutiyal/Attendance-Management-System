# AttendFlow FAQ

**Who can add students?** Only Admin. Faculty can record attendance for allocated subjects and sections.

**How does a student sign in?** Use the registered roll number as username and the initial password assigned by Admin.

**Can faculty mark any subject?** No. Admin must allocate the subject and section to the faculty account first.

**Why does attendance reject a duplicate?** A student/session combination must not be recorded twice. A correction request is used to change a previously recorded status.

**Who reviews corrections?** Admin and HOD accounts.

**How is attendance percentage calculated?** Present records divided by all recorded attendance entries, multiplied by 100.

**What is the shortage threshold?** The current report flags values below 75%. Confirm your institution's policy before using it for decisions.

**Can I import a spreadsheet?** Export the student list as UTF-8 CSV and include `name,roll_no,course,password`; `section` is optional. Excel files are not imported directly.

**What is FMEA RPN?** Risk Priority Number is Severity × Occurrence × Detection, each rated 1–10. It is a prioritization aid, not a guarantee of risk.

**What is PDCA?** Plan, Do, Check and Act. Admin can create improvement items and update the Check/Act notes and status.

**Where is the database?** By default, `attendance.db` beside `app.py`. Set `ATTENDFLOW_DB` to a persistent path for deployment.

**Will Render retain SQLite data?** Not on an ordinary ephemeral filesystem. Configure a persistent disk or use a managed database.

**Does this release include SMS/email notifications, QR/biometric attendance or PDF export?** No. Those are future enhancements.
