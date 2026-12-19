# AttendFlow User Manual

## Sign in
Open the application and choose your account type. Use the username for staff or roll number for students. Passwords are stored as hashes.

## Administrator workflow
1. Sign in using the configured `ADMIN_USERNAME` and `ADMIN_PASSWORD_HASH` credentials.
2. Create departments, courses, semesters and subjects in Academic setup.
3. Create Faculty, HOD and Management accounts. Use temporary passwords of at least eight characters.
4. Allocate each faculty account to subject and section combinations.
5. Add students individually or import a CSV. Manual student creation can generate and display a one-time initial password if the password field is left blank. For bulk import, `password` is required in the CSV.
6. Create attendance sessions for the appropriate subject, faculty, date and section.
7. Review correction requests and open TQM & Reports to maintain quality registers.

## Faculty workflow
1. Sign in as Faculty.
2. Confirm the subject/section has been allocated by Admin.
3. Create an attendance session for the assigned subject and section.
4. Note the session ID shown in the confirmation message.
5. Use Mark attendance with the session ID, student and Present/Absent status. The student's section must match the session.
6. Duplicate entries are rejected; use the correction workflow for changes.

## Student workflow
1. Sign in using the registered roll number and initial password.
2. View attendance history and percentage.
3. Submit a correction request with the opposite status and a reason of at least five characters.
4. Track the result by checking the record again after review.

## HOD and Management
HOD can review correction requests and view reports. Management can view institutional summaries, department counts, shortage lists and reports. Department-scoped restrictions are not yet fully implemented; use this release only with appropriate internal access controls.

## Attendance and shortage calculation
Attendance percentage is Present entries divided by all recorded entries multiplied by 100. The shortage report currently uses a 75% threshold. It is calculated from recorded data only and should not be treated as an official academic eligibility decision without institutional verification.

## CSV import
The file must be UTF-8 CSV with `name,roll_no,course,password` headers. `section` is optional. Passwords must contain at least eight characters. Duplicate roll numbers and invalid rows are skipped. Distribute temporary passwords securely and ask students to change them through an approved process; self-service password change is not included yet.
