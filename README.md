# AttendFlow – Smart Attendance Management System

<p align="center">
  <strong>A Role-Based, Session-Oriented Attendance Management Platform</strong>
</p>

<p align="center">
  Built with Python · Flask · SQLite · HTML · CSS
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.x-blue?logo=python" alt="Python">
  <img src="https://img.shields.io/badge/Flask-Web%20Framework-black?logo=flask" alt="Flask">
  <img src="https://img.shields.io/badge/Database-SQLite-blue?logo=sqlite" alt="SQLite">
  <img src="https://img.shields.io/badge/Status-Active-success" alt="Status">
  <img src="https://img.shields.io/badge/Project-Academic-orange" alt="Academic Project">
</p>

---

## Overview

**AttendFlow** is a web-based Attendance Management System designed to simplify academic attendance operations and improve institutional record management.

The platform provides a centralized environment where administrators, faculty members, students, Heads of Department (HODs), and management users can access role-specific functionality.

Unlike basic attendance applications, AttendFlow combines session-based attendance tracking with academic administration, timetable management, correction workflows, reporting, and Total Quality Management (TQM) features.

The system is developed using Flask and SQLite, with a responsive web interface designed for practical academic use.

## Key Features

### 1. Role-Based Access

AttendFlow supports multiple user roles:

- **Admin:** Manage academic records, users, departments, courses, subjects, and faculty allocations.
- **Faculty:** Access assigned subjects, manage attendance sessions, and view relevant attendance records.
- **Student:** View personal attendance history, attendance percentage, and correction requests.
- **HOD:** Access department-oriented academic and quality information.
- **Management:** Access institutional overview and management-related information.

Access to features is controlled through user roles and application permissions.

### 2. Attendance Management

- Session-based attendance recording.
- Mark students as Present or Absent.
- View attendance records and history.
- Track total present and absent records.
- Calculate overall attendance percentage.
- Prevent duplicate attendance entries through application validation.
- Maintain attendance records in SQLite.

### 3. Academic Administration

- Student management.
- Faculty account management.
- Department management.
- Course management.
- Semester management.
- Subject management.
- Faculty-subject allocation.
- Section-based academic organization.

### 4. Dashboard and Analytics

Role-specific dashboards provide relevant academic information.

Dashboard capabilities include:

- Active student statistics.
- Total present records.
- Total absent records.
- Overall attendance rate.
- Pending correction information.
- Recent attendance activity.
- Academic overview.

### 5. Timetable Management

- Create and manage timetable entries.
- Organize schedules by day and time.
- Assign faculty, subjects, sections, and rooms.
- Validate timetable conflicts involving faculty, rooms, and sections.
- Extract timetable information using OCR-assisted processing.
- Review extracted timetable information before importing it.

### 6. Attendance Correction Workflow

- Submit attendance correction requests.
- Track pending correction requests.
- Review correction requests through authorized roles.
- Maintain attendance-related accountability.

### 7. Total Quality Management (TQM)

AttendFlow incorporates quality-management functionality to support continuous academic improvement.

Available quality-oriented modules include:

- Failure Mode and Effects Analysis (FMEA).
- Plan-Do-Check-Act (PDCA).
- Quality records.
- Attendance shortage identification.
- TQM and reporting dashboard.

### 8. Reports and Audit

- Attendance reports.
- Student attendance information.
- CSV attendance export.
- Audit log records.
- Attendance shortage monitoring.

### 9. User Support

- Help and FAQ page.
- About page.
- Health-check endpoint.
- User-friendly navigation.
- Responsive interface.

---

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python |
| Web Framework | Flask |
| Frontend | HTML5, CSS3, Jinja2 |
| Database | SQLite |
| Database Access | Python SQLite3 |
| Authentication | Session-based authentication |
| Data Processing | Python |
| Timetable Processing | OCR-assisted extraction |
| Version Control | Git and GitHub |
| Development Environment | GitHub Codespaces / VS Code |

## Application Architecture

```text
                 AttendFlow
                      |
               Web Interface
                      |
                Flask Backend
                      |
          Authentication & Sessions
                      |
              Role-Based Access
                      |
       +--------------+--------------+
       |              |              |
   Admin Module   Faculty Module  Student Module
       |              |              |
       +--------------+--------------+
                      |
             Academic Management
                      |
        Attendance & Timetable System
                      |
           TQM, Reports and Audit
                      |
                SQLite Database
```

## Project Structure

```text
Attendance-Management-System/
│
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
│
├── templates/
│   ├── base.html
│   ├── dashboard.html
│   ├── student.html
│   ├── management.html
│   ├── login.html
│   ├── help.html
│   ├── about.html
│   └── ...
│
├── static/
│   └── style.css
│
├── tests/
│   └── test_app.py
│
└── android-app/
    └── ...
```

*The structure above shows the main application areas. Some additional templates, database files, and supporting modules may be generated or maintained during development.*

---

## Installation and Setup

### Prerequisites

Install the following:

- Python 3.10 or later.
- Git.
- VS Code or GitHub Codespaces.
- A modern web browser.

### Step 1: Clone the Repository

```bash
git clone https://github.com/NeerajNoutiyal/Attendance-Management-System.git
```

### Step 2: Open the Project

```bash
cd Attendance-Management-System
```

### Step 3: Create a Virtual Environment

Windows:

```bash
python -m venv venv
venv\Scripts\activate
```

Linux / GitHub Codespaces:

```bash
python3 -m venv venv
source venv/bin/activate
```

### Step 4: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 5: Configure Environment Variables

Set a secure Flask secret key and administrator credentials before running the application.

Example for Linux / Codespaces:

```bash
export FLASK_SECRET_KEY="replace-with-a-secure-random-secret"
export ADMIN_USERNAME="admin"
export ADMIN_PASSWORD_HASH="your-generated-password-hash"
```

Do not commit real credentials, password hashes, or secret keys to GitHub.

### Step 6: Run the Application

```bash
python -m flask --app app run --host 0.0.0.0 --port 5000
```

Open the application in your browser:

```text
http://127.0.0.1:5000
```

In GitHub Codespaces, open port **5000** from the Ports panel.

---

## Running Tests

Run the automated test suite:

```bash
python -m pytest -q
```

Check Python syntax:

```bash
python -m py_compile app.py
```

Check Git changes:

```bash
git diff --check
```

---

## Security Considerations

AttendFlow incorporates application-level security practices, including:

- Role-based access control.
- Session-based authentication.
- Password-hash-based administrator configuration.
- Server-side request handling.
- Attendance validation.
- Audit logging.
- Environment-based secret configuration.

**Deployment recommendation:** Use HTTPS, strong passwords, secure session configuration, and regular database backups before deploying the application for real institutional use.

## Future Enhancements

Potential improvements include:

- Advanced attendance analytics and visualization.
- Automated timetable-to-attendance session generation.
- Email and notification integration.
- QR-based attendance verification.
- Advanced departmental analytics.
- PDF report generation.
- Improved mobile application integration.
- Expanded automated testing.

These are planned enhancement areas and are not all implemented in the current version.

---

## Project Information

| Detail | Information |
|---|---|
| Project Name | AttendFlow |
| Project Type | Web-Based Attendance Management System |
| Domain | Education Technology |
| Backend | Python and Flask |
| Database | SQLite |
| Developer | Neeraj Noutiyal |
| Institution | Amrapali University |
| Course | B.Tech – Computer Science and Engineering (AI & ML) |

## Repository

**GitHub:**  
https://github.com/NeerajNoutiyal/Attendance-Management-System

## Contributing

Suggestions, bug reports, and improvements are welcome.

1. Fork the repository.
2. Create a new branch.
3. Implement your changes.
4. Test your changes.
5. Submit a pull request.

## License

This project is available for educational and learning purposes. Add a formal open-source license to the repository if you intend to distribute it under specific reuse permissions.

---

<p align="center">
  <strong>AttendFlow – Making Academic Attendance Management Smarter.</strong>
  <br>
  Designed and developed by Neeraj Noutiyal.
</p>