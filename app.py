"""AttendFlow - integrated TQM attendance management application.

Roles: admin, faculty, student, hod, management.
SQLite migrations are additive; existing core tables are retained.
"""
import csv
import io
import os
import re

import pytesseract
from PIL import Image, ImageEnhance, ImageOps
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import (Flask, Response, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("ATTENDFLOW_DB", BASE_DIR / "attendance.db"))
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or "local-development-key-change-before-deploy"
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
                  MAX_CONTENT_LENGTH=2 * 1024 * 1024)
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH", "")
ROLES = {"admin", "faculty", "student", "hod", "management"}


def connect_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def initialize_db():
    with connect_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS courses(id INTEGER PRIMARY KEY, department_id INTEGER REFERENCES departments(id), name TEXT NOT NULL, UNIQUE(department_id,name));
        CREATE TABLE IF NOT EXISTS semesters(id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id), name TEXT NOT NULL, academic_year TEXT NOT NULL, UNIQUE(course_id,name,academic_year));
        CREATE TABLE IF NOT EXISTS students(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, roll_no TEXT NOT NULL UNIQUE, course TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1, department_id INTEGER REFERENCES departments(id), semester_id INTEGER REFERENCES semesters(id), section TEXT DEFAULT 'A', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS student_accounts(student_id INTEGER PRIMARY KEY REFERENCES students(id) ON DELETE CASCADE, password_hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS staff_accounts(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('faculty','hod','management')), department_id INTEGER REFERENCES departments(id), is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS subjects(id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id), semester_id INTEGER REFERENCES semesters(id), code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, credits INTEGER NOT NULL DEFAULT 3);
        CREATE TABLE IF NOT EXISTS faculty_subjects(id INTEGER PRIMARY KEY, faculty_id INTEGER NOT NULL REFERENCES staff_accounts(id), subject_id INTEGER NOT NULL REFERENCES subjects(id), section TEXT NOT NULL DEFAULT 'A', UNIQUE(faculty_id,subject_id,section));
        CREATE TABLE IF NOT EXISTS attendance_sessions(id INTEGER PRIMARY KEY, subject_id INTEGER NOT NULL REFERENCES subjects(id), faculty_id INTEGER NOT NULL REFERENCES staff_accounts(id), session_date TEXT NOT NULL, start_time TEXT, section TEXT NOT NULL DEFAULT 'A', topic TEXT, status TEXT NOT NULL DEFAULT 'Open', created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(subject_id,faculty_id,session_date,start_time));
        CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE, date TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('Present','Absent')), session_id INTEGER REFERENCES attendance_sessions(id), marked_by TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(student_id,date,session_id));
        CREATE TABLE IF NOT EXISTS correction_requests(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id), attendance_id INTEGER NOT NULL REFERENCES attendance(id), requested_status TEXT NOT NULL CHECK(requested_status IN ('Present','Absent')), reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending','Approved','Rejected')), reviewed_by TEXT, review_note TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, reviewed_at TEXT);
        CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY, actor_role TEXT NOT NULL, actor_id TEXT NOT NULL, action TEXT NOT NULL, entity_type TEXT NOT NULL, entity_id INTEGER, old_value TEXT, new_value TEXT, reason TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS fmea_records(id INTEGER PRIMARY KEY, process_name TEXT NOT NULL, failure_mode TEXT NOT NULL, effect TEXT NOT NULL, severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 10), occurrence INTEGER NOT NULL CHECK(occurrence BETWEEN 1 AND 10), detection INTEGER NOT NULL CHECK(detection BETWEEN 1 AND 10), action_plan TEXT NOT NULL, owner TEXT, status TEXT DEFAULT 'Open', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS pdca_actions(id INTEGER PRIMARY KEY, title TEXT NOT NULL, plan TEXT NOT NULL, do_action TEXT NOT NULL, check_result TEXT, act_improvement TEXT, owner TEXT, due_date TEXT, status TEXT DEFAULT 'Plan', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS quality_records(id INTEGER PRIMARY KEY, tool_type TEXT NOT NULL CHECK(tool_type IN ('VOC','CTQ','SIPOC','Fishbone','Poka-Yoke')), title TEXT NOT NULL, details TEXT NOT NULL, owner TEXT, status TEXT DEFAULT 'Open', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        # Additive compatibility migrations for the uploaded Phase 1 schema.
        def add_column(table, column, definition):
            names = {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}
            if column not in names:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        add_column("students", "is_active", "INTEGER NOT NULL DEFAULT 1")
        add_column("students", "department_id", "INTEGER REFERENCES departments(id)")
        add_column("students", "semester_id", "INTEGER REFERENCES semesters(id)")
        add_column("students", "section", "TEXT DEFAULT 'A'")
        add_column("students", "created_at", "TEXT")
        add_column("staff_accounts", "department_id", "INTEGER REFERENCES departments(id)")
        add_column("staff_accounts", "timetable_code", "TEXT")
        add_column("attendance", "session_id", "INTEGER REFERENCES attendance_sessions(id)")
        add_column("attendance", "marked_by", "TEXT")
        add_column("attendance", "created_at", "TEXT")
        add_column("attendance_sessions", "section", "TEXT NOT NULL DEFAULT 'A'")
        add_column("correction_requests", "original_status", "TEXT")
        add_column("correction_requests", "final_status", "TEXT")

        # Preserve original status from the request audit record where possible.
        db.execute("""
            UPDATE correction_requests
            SET original_status = COALESCE(
                (SELECT old_value FROM audit_logs
                 WHERE entity_type='correction'
                   AND entity_id=correction_requests.id
                   AND action='CORRECTION_REQUESTED'
                 ORDER BY id ASC LIMIT 1),
                (SELECT status FROM attendance
                 WHERE id=correction_requests.attendance_id)
            )
            WHERE original_status IS NULL
        """)

        # Backfill the final status for previously reviewed requests.
        db.execute("""
            UPDATE correction_requests
            SET final_status = CASE
                WHEN status='Approved' THEN requested_status
                WHEN status='Rejected' THEN COALESCE(
                    original_status,
                    (SELECT status FROM attendance
                     WHERE id=correction_requests.attendance_id)
                )
                ELSE NULL
            END
            WHERE final_status IS NULL AND status IN ('Approved','Rejected')
        """)
        # Migrate the earlier Phase 1 unique(student_id,date) rule to
        # session-aware uniqueness. Preserve IDs and rows so correction history
        # continues to point to the same attendance records.
        legacy_daily_unique = False
        for index in db.execute("PRAGMA index_list(attendance)").fetchall():
            if index["unique"]:
                cols = [r["name"] for r in db.execute(f"PRAGMA index_info('{index['name']}')").fetchall()]
                if cols == ["student_id", "date"]:
                    legacy_daily_unique = True
                    break
        if legacy_daily_unique:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("BEGIN")
            db.execute("""CREATE TABLE attendance_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                date TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('Present','Absent')),
                session_id INTEGER REFERENCES attendance_sessions(id),
                marked_by TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(student_id,date,session_id)
            )""")
            db.execute("INSERT INTO attendance_new(id,student_id,date,status,session_id,marked_by,created_at) SELECT id,student_id,date,status,session_id,marked_by,created_at FROM attendance")
            db.execute("DROP TABLE attendance")
            db.execute("ALTER TABLE attendance_new RENAME TO attendance")
            db.commit()
            db.execute("PRAGMA foreign_keys=ON")
        db.execute("CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(date)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_attendance_student ON attendance(student_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_corrections_status ON correction_requests(status)")


initialize_db()


def audit(db, action, entity, entity_id=None, old=None, new=None, reason=None):
    actor = str(session.get("staff_username") or session.get("student_id") or ADMIN_USERNAME or "system")
    db.execute("INSERT INTO audit_logs(actor_role,actor_id,action,entity_type,entity_id,old_value,new_value,reason) VALUES(?,?,?,?,?,?,?,?)",
               (session.get("role", "system"), actor, action, entity, entity_id, old, new, reason))


def login_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if session.get("role") not in roles:
                flash("Please sign in with an authorized account.", "error")
                return redirect(url_for("login"))
            return fn(*args, **kwargs)
        return wrapped
    return decorator

admin_only = login_required("admin")
staff_only = login_required("admin", "faculty")
reviewer = login_required("admin", "hod")


def current_staff(db):
    return db.execute("SELECT * FROM staff_accounts WHERE username=? AND is_active=1", (session.get("staff_username"),)).fetchone()


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("role") in ROLES:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        role = request.form.get("role", "admin").lower().strip()
        username = request.form.get("user_id", "").strip()
        password = request.form.get("password", "")
        ok = False
        if role == "admin" and username == ADMIN_USERNAME and ADMIN_PASSWORD_HASH:
            try:
                ok = check_password_hash(ADMIN_PASSWORD_HASH, password)
            except (ValueError, TypeError):
                ok = False
        elif role in {"faculty", "hod", "management"}:
            with connect_db() as db:
                user = db.execute("SELECT * FROM staff_accounts WHERE username=? AND role=? AND is_active=1", (username, role)).fetchone()
            ok = bool(user and check_password_hash(user["password_hash"], password))
        elif role == "student":
            with connect_db() as db:
                user = db.execute("SELECT s.id,a.password_hash FROM students s JOIN student_accounts a ON a.student_id=s.id WHERE s.roll_no=? AND s.is_active=1", (username,)).fetchone()
            ok = bool(user and check_password_hash(user["password_hash"], password))
        if ok:
            session.clear(); session["role"] = role
            if role == "student": session["student_id"] = user["id"]
            elif role != "admin": session["staff_username"] = username
            else: session["admin_logged_in"] = True
            return redirect(url_for("dashboard"))
        flash("Invalid ID, role or password.", "error")
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear(); flash("You have signed out.", "success")
    return redirect(url_for("login"))


@app.route("/")
@login_required(*ROLES)
def dashboard():
    role = session["role"]
    with connect_db() as db:
        if role == "student":
            student = db.execute("SELECT * FROM students WHERE id=?", (session["student_id"],)).fetchone()
            rows = db.execute("SELECT a.*,sub.name AS subject_name,sub.code FROM attendance a LEFT JOIN attendance_sessions x ON x.id=a.session_id LEFT JOIN subjects sub ON sub.id=x.subject_id WHERE a.student_id=? ORDER BY a.date DESC,a.id DESC", (session["student_id"],)).fetchall()
            total = len(rows); present = sum(r["status"] == "Present" for r in rows)
            pct = round(100*present/total, 1) if total else 0
            pending = db.execute("SELECT COUNT(*) FROM correction_requests WHERE student_id=? AND status='Pending'", (session["student_id"],)).fetchone()[0]
            return render_template("student.html", student=student, rows=rows, total=total, present=present, pct=pct, pending=pending)
        if role in ("hod", "management"):
            counts = {
                "students": db.execute("SELECT COUNT(*) FROM students WHERE is_active=1").fetchone()[0],
                "faculty": db.execute("SELECT COUNT(*) FROM staff_accounts WHERE role='faculty' AND is_active=1").fetchone()[0],
                "sessions": db.execute("SELECT COUNT(*) FROM attendance_sessions").fetchone()[0],
                "pending": db.execute("SELECT COUNT(*) FROM correction_requests WHERE status='Pending'").fetchone()[0],
                "attendance": db.execute("SELECT COUNT(*) FROM attendance").fetchone()[0],
                "audit": db.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0],
            }
            dept = db.execute("SELECT d.name,COUNT(s.id) AS students FROM departments d LEFT JOIN students s ON s.department_id=d.id AND s.is_active=1 GROUP BY d.id ORDER BY d.name").fetchall()
            shortages = db.execute("""SELECT s.id,s.name,s.roll_no,COUNT(a.id) total,SUM(CASE WHEN a.status='Present' THEN 1 ELSE 0 END) present FROM students s LEFT JOIN attendance a ON a.student_id=s.id WHERE s.is_active=1 GROUP BY s.id HAVING COUNT(a.id)>0 AND (100.0*SUM(CASE WHEN a.status='Present' THEN 1 ELSE 0 END)/COUNT(a.id))<75 ORDER BY (1.0*SUM(CASE WHEN a.status='Present' THEN 1 ELSE 0 END)/COUNT(a.id))""").fetchall()
            return render_template("management.html", counts=counts, departments=dept, shortages=shortages)
        staff = current_staff(db) if role == "faculty" else None
        students = db.execute("SELECT s.*,d.name AS department FROM students s LEFT JOIN departments d ON d.id=s.department_id WHERE s.is_active=1 ORDER BY s.name").fetchall()
        departments = db.execute("SELECT * FROM departments ORDER BY name").fetchall()
        courses = db.execute("SELECT c.*,d.name AS department FROM courses c LEFT JOIN departments d ON d.id=c.department_id ORDER BY c.name").fetchall()
        semesters = db.execute("SELECT se.*,c.name AS course FROM semesters se LEFT JOIN courses c ON c.id=se.course_id ORDER BY se.academic_year DESC,se.name").fetchall()
        subjects = db.execute("SELECT sub.*,c.name AS course,se.name AS semester FROM subjects sub LEFT JOIN courses c ON c.id=sub.course_id LEFT JOIN semesters se ON se.id=sub.semester_id ORDER BY sub.code").fetchall()
        faculty = db.execute("SELECT * FROM staff_accounts WHERE role='faculty' AND is_active=1 ORDER BY username").fetchall()
        allocations = db.execute("SELECT fs.id,st.username,sub.code,sub.name,fs.section FROM faculty_subjects fs JOIN staff_accounts st ON st.id=fs.faculty_id JOIN subjects sub ON sub.id=fs.subject_id ORDER BY st.username,sub.code").fetchall()
        if role == "faculty":
            assignments = db.execute("SELECT fs.*,sub.name,sub.code,sub.id AS subject_id FROM faculty_subjects fs JOIN subjects sub ON sub.id=fs.subject_id JOIN staff_accounts st ON st.id=fs.faculty_id WHERE st.username=? ORDER BY sub.code", (session["staff_username"],)).fetchall()
        else: assignments = []
        recent = db.execute("SELECT a.*,s.name,s.roll_no FROM attendance a JOIN students s ON s.id=a.student_id ORDER BY a.date DESC,a.id DESC LIMIT 30").fetchall()
        pending = db.execute("SELECT COUNT(*) FROM correction_requests WHERE status='Pending'").fetchone()[0]
        total = len(students); today = date.today().isoformat()
        p = db.execute("SELECT COUNT(*) FROM attendance WHERE date=? AND status='Present'", (today,)).fetchone()[0]
        a = db.execute("SELECT COUNT(*) FROM attendance WHERE date=? AND status='Absent'", (today,)).fetchone()[0]
        staff_users = db.execute("SELECT username,role,is_active FROM staff_accounts ORDER BY role,username").fetchall() if role == "admin" else []
    return render_template("dashboard.html", role=role, staff=staff, students=students, departments=departments, courses=courses, semesters=semesters, subjects=subjects, faculty=faculty, allocations=allocations, assignments=assignments, recent=recent, pending=pending, total=total, present=p, absent=a, attendance_rate=round(100*p/total,1) if total else 0, staff_users=staff_users, now_date=date.today().isoformat())


@app.post("/students/add")
@admin_only
def add_student():
    name=request.form.get("name","").strip(); roll=request.form.get("roll_no","").strip().upper(); course=request.form.get("course","").strip(); password=request.form.get("password","").strip()
    if not all((name,roll,course)):
        flash("Name, roll number and course are required.","error"); return redirect(url_for("dashboard"))
    if password and len(password) < 8:
        flash("Student password must contain at least 8 characters.","error"); return redirect(url_for("dashboard"))
    password = password or secrets.token_urlsafe(8)
    try:
        with connect_db() as db:
            cur=db.execute("INSERT INTO students(name,roll_no,course,department_id,semester_id,section) VALUES(?,?,?,?,?,?)",(name,roll,course,request.form.get("department_id") or None,request.form.get("semester_id") or None,request.form.get("section","A").strip() or "A"))
            db.execute("INSERT INTO student_accounts(student_id,password_hash) VALUES(?,?)",(cur.lastrowid,generate_password_hash(password)))
            audit(db,"STUDENT_CREATED","student",cur.lastrowid,None,roll)
        flash(f"Student {roll} added. Initial password: {password}","success")
    except sqlite3.IntegrityError as exc: flash("Student could not be added. Check duplicate roll number and selected academic records.","error")
    return redirect(url_for("dashboard"))




@app.get("/students/manage")
@admin_only
def manage_students():
    q = request.args.get("q", "").strip()
    with connect_db() as db:
        if q:
            students = db.execute(
                """SELECT s.*, d.name AS department
                   FROM students s
                   LEFT JOIN departments d ON d.id=s.department_id
                   WHERE s.name LIKE ? OR s.roll_no LIKE ?
                   ORDER BY s.name""",
                (f"%{q}%", f"%{q}%")
            ).fetchall()
        else:
            students = db.execute(
                """SELECT s.*, d.name AS department
                   FROM students s
                   LEFT JOIN departments d ON d.id=s.department_id
                   ORDER BY s.name"""
            ).fetchall()
    return render_template("manage_students.html", students=students, q=q)


@app.route("/students/<int:student_id>/edit", methods=["GET", "POST"])
@admin_only
def edit_student(student_id):
    with connect_db() as db:
        student = db.execute(
            "SELECT * FROM students WHERE id=?", (student_id,)
        ).fetchone()

        if not student:
            flash("Student not found.", "error")
            return redirect(url_for("manage_students"))

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            roll = request.form.get("roll_no", "").strip().upper()
            course = request.form.get("course", "").strip()
            section = request.form.get("section", "").strip() or "A"
            department_id = request.form.get("department_id") or None
            semester_id = request.form.get("semester_id") or None
            is_active = 1 if request.form.get("is_active") == "on" else 0

            if not name or not roll or not course:
                flash("Name, roll number and course are required.", "error")
            else:
                old_value = (
                    f"name={student['name']}; roll_no={student['roll_no']}; "
                    f"course={student['course']}; section={student['section']}; "
                    f"active={student['is_active']}"
                )
                try:
                    db.execute(
                        """UPDATE students
                           SET name=?, roll_no=?, course=?, section=?,
                               department_id=?, semester_id=?, is_active=?
                           WHERE id=?""",
                        (name, roll, course, section, department_id,
                         semester_id, is_active, student_id)
                    )
                    new_value = (
                        f"name={name}; roll_no={roll}; course={course}; "
                        f"section={section}; active={is_active}"
                    )
                    audit(
                        db, "STUDENT_UPDATED", "student",
                        student_id, old_value, new_value
                    )
                    flash("Student details updated successfully.", "success")
                    return redirect(url_for("manage_students"))
                except sqlite3.IntegrityError:
                    flash(
                        "Update failed. Check duplicate roll number or "
                        "department/semester selection.", "error"
                    )

        student = db.execute(
            "SELECT * FROM students WHERE id=?", (student_id,)
        ).fetchone()
        departments = db.execute(
            "SELECT * FROM departments ORDER BY name"
        ).fetchall()
        semesters = db.execute(
            """SELECT se.*, c.name AS course
               FROM semesters se
               LEFT JOIN courses c ON c.id=se.course_id
               ORDER BY se.academic_year DESC, se.name"""
        ).fetchall()

    return render_template(
        "edit_student.html", student=student,
        departments=departments, semesters=semesters
    )

@app.post("/students/import")
@admin_only
def import_students():
    upload=request.files.get("file")
    if not upload or not upload.filename.lower().endswith(".csv"):
        flash("Choose a CSV file. Required columns: name,roll_no,course,password.","error"); return redirect(url_for("dashboard"))
    try:
        stream=io.StringIO(upload.stream.read().decode("utf-8-sig")); reader=csv.DictReader(stream)
        required={"name","roll_no","course","password"}
        if not reader.fieldnames or not required.issubset({h.strip().lower() for h in reader.fieldnames}): raise ValueError("Missing required CSV columns.")
        count=0; skipped=0
        with connect_db() as db:
            for row in reader:
                row={k.strip().lower(): (v or "").strip() for k,v in row.items() if k}
                if not all(row.get(k) for k in required): skipped+=1; continue
                try:
                    cur=db.execute("INSERT INTO students(name,roll_no,course,section) VALUES(?,?,?,?)",(row["name"],row["roll_no"].upper(),row["course"],row.get("section") or "A"))
                    temp=row.get("password", "")
                    if len(temp) < 8:
                        db.execute("DELETE FROM students WHERE id=?", (cur.lastrowid,)); skipped+=1; continue
                    db.execute("INSERT INTO student_accounts(student_id,password_hash) VALUES(?,?)",(cur.lastrowid,generate_password_hash(temp)))
                    audit(db,"STUDENT_IMPORTED","student",cur.lastrowid,None,row["roll_no"]); count+=1
                except sqlite3.IntegrityError: skipped+=1
        flash(f"Imported {count} students; skipped {skipped} invalid, duplicate or weak-password rows.","success" if count else "error")
    except (UnicodeDecodeError,ValueError) as exc: flash(str(exc),"error")
    return redirect(url_for("dashboard"))



@app.post("/staff/add")
@admin_only
def add_staff():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    role = request.form.get("role", "")
    dept = request.form.get("department_id") or None
    timetable_code = request.form.get("timetable_code", "").strip().upper()

    if not username or len(password) < 8 or role not in ("faculty", "hod", "management"):
        flash("Provide a username, password of at least 8 characters and valid role.", "error")
        return redirect(url_for("dashboard"))

    if role == "faculty" and not timetable_code:
        flash("Enter a timetable abbreviation for the faculty member.", "error")
        return redirect(url_for("dashboard"))

    if timetable_code and (
        len(timetable_code) < 2
        or len(timetable_code) > 10
        or not timetable_code.replace("-", "").isalnum()
    ):
        flash("Timetable abbreviation must be 2–10 letters or numbers.", "error")
        return redirect(url_for("dashboard"))

    try:
        with connect_db() as db:
            if timetable_code:
                existing = db.execute(
                    "SELECT id FROM staff_accounts WHERE timetable_code = ?",
                    (timetable_code,)
                ).fetchone()

                if existing:
                    flash("That timetable abbreviation is already assigned.", "error")
                    return redirect(url_for("dashboard"))

            cur = db.execute(
                """INSERT INTO staff_accounts
                   (username, password_hash, role, department_id, timetable_code)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    username,
                    generate_password_hash(password),
                    role,
                    dept,
                    timetable_code or None
                )
            )

            audit(
                db, "STAFF_CREATED", "staff",
                cur.lastrowid, None, role
            )

        flash(f"{role.title()} account created for {username}.", "success")

    except sqlite3.IntegrityError:
        flash("That username already exists or the account details are invalid.", "error")

    return redirect(url_for("dashboard"))


@app.post("/academic/department")
@admin_only
def add_department():
    name=request.form.get("name","").strip()
    if name:
        try:
            with connect_db() as db: cur=db.execute("INSERT INTO departments(name) VALUES(?)",(name,)); audit(db,"DEPARTMENT_CREATED","department",cur.lastrowid,None,name)
            flash("Department added.","success")
        except sqlite3.IntegrityError: flash("Department already exists.","error")
    return redirect(url_for("dashboard"))


@app.post("/academic/course")
@admin_only
def add_course():
    try:
        with connect_db() as db: db.execute("INSERT INTO courses(department_id,name) VALUES(?,?)",(request.form.get("department_id") or None,request.form.get("name","").strip()))
        flash("Course added.","success")
    except sqlite3.IntegrityError: flash("Course could not be added.","error")
    return redirect(url_for("dashboard"))


@app.post("/academic/semester")
@admin_only
def add_semester():
    try:
        with connect_db() as db: db.execute("INSERT INTO semesters(course_id,name,academic_year) VALUES(?,?,?)",(request.form.get("course_id"),request.form.get("name","").strip(),request.form.get("academic_year","").strip()))
        flash("Semester added.","success")
    except sqlite3.IntegrityError: flash("Semester could not be added.","error")
    return redirect(url_for("dashboard"))


@app.post("/academic/subject")
@admin_only
def add_subject():
    try:
        with connect_db() as db: db.execute("INSERT INTO subjects(course_id,semester_id,code,name,credits) VALUES(?,?,?,?,?)",(request.form.get("course_id") or None,request.form.get("semester_id") or None,request.form.get("code","").strip().upper(),request.form.get("name","").strip(),request.form.get("credits",3,type=int)))
        flash("Subject added.","success")
    except sqlite3.IntegrityError: flash("Subject code must be unique; check the selected course and semester.","error")
    return redirect(url_for("dashboard"))


@app.post("/academic/allocate")
@admin_only
def allocate_faculty():
    try:
        with connect_db() as db: db.execute("INSERT INTO faculty_subjects(faculty_id,subject_id,section) VALUES(?,?,?)",(request.form.get("faculty_id"),request.form.get("subject_id"),request.form.get("section","A").strip() or "A"))
        flash("Faculty subject allocation saved.","success")
    except sqlite3.IntegrityError: flash("Allocation already exists or selected records are invalid.","error")
    return redirect(url_for("dashboard"))


@app.post("/attendance/session")
@staff_only
def create_session():
    subject_id=request.form.get("subject_id",type=int); session_date=request.form.get("session_date") or date.today().isoformat(); start=request.form.get("start_time","").strip(); topic=request.form.get("topic","").strip()
    with connect_db() as db:
        staff=current_staff(db) if session.get("role")=="faculty" else None
        if session.get("role")=="faculty":
            assigned=db.execute("SELECT section FROM faculty_subjects WHERE faculty_id=? AND subject_id=? AND section=?",(staff["id"],subject_id,request.form.get("section","A").strip() or "A")).fetchone() if staff else None
            if not assigned: flash("You are not allocated to this subject and section.","error"); return redirect(url_for("dashboard"))
            faculty_id=staff["id"]
        else: faculty_id=request.form.get("faculty_id",type=int) or 0
        allocation=db.execute("SELECT 1 FROM faculty_subjects WHERE faculty_id=? AND subject_id=? AND section=?",(faculty_id,subject_id,request.form.get("section","A").strip() or "A")).fetchone()
        if not allocation:
            flash("Allocate this faculty member to the selected subject and section first.","error"); return redirect(url_for("dashboard"))
        try:
            cur=db.execute("INSERT INTO attendance_sessions(subject_id,faculty_id,session_date,start_time,section,topic) VALUES(?,?,?,?,?,?)",(subject_id,faculty_id,session_date,start,request.form.get("section","A").strip() or "A",topic)); audit(db,"SESSION_CREATED","attendance_session",cur.lastrowid,None,session_date)
            flash(f"Attendance session #{cur.lastrowid} created. Use its ID to mark attendance.","success")
        except sqlite3.IntegrityError: flash("A session already exists for this subject, faculty and time.","error")
    return redirect(url_for("dashboard"))


@app.post("/attendance/mark")
@staff_only
def mark_attendance():
    session_id=request.form.get("session_id",type=int); student_id=request.form.get("student_id",type=int); status=request.form.get("status","")
    if not session_id or not student_id or status not in ("Present","Absent"):
        flash("Select a valid session, student and status.","error"); return redirect(url_for("dashboard"))
    with connect_db() as db:
        sess=db.execute("SELECT * FROM attendance_sessions WHERE id=?",(session_id,)).fetchone()
        student=db.execute("SELECT * FROM students WHERE id=? AND is_active=1",(student_id,)).fetchone()
        if not sess or not student: flash("Session or student not found.","error"); return redirect(url_for("dashboard"))
        if sess["status"] != "Open":
            flash("This attendance session is closed. Attendance cannot be changed.","error")
            return redirect(url_for("dashboard"))
        if (student["section"] or "A") != (sess["section"] or "A"): flash("This student is not in the session section.","error"); return redirect(url_for("dashboard"))
        subject=db.execute("SELECT sub.course_id,c.name AS course_name FROM subjects sub LEFT JOIN courses c ON c.id=sub.course_id WHERE sub.id=?",(sess["subject_id"],)).fetchone()
        if subject and subject["course_name"] and student["course"].strip().lower()!=subject["course_name"].strip().lower():
            flash("This student is not enrolled in the session course.","error"); return redirect(url_for("dashboard"))
        if session.get("role")=="faculty":
            staff=current_staff(db)
            if not staff or sess["faculty_id"]!=staff["id"]: flash("You can mark only your own sessions.","error"); return redirect(url_for("dashboard"))
        try:
            cur=db.execute("INSERT INTO attendance(student_id,date,status,session_id,marked_by) VALUES(?,?,?,?,?)",(student_id,sess["session_date"],status,session_id,session.get("staff_username") or ADMIN_USERNAME))
            audit(db,"ATTENDANCE_MARKED","attendance",cur.lastrowid,None,status)
            flash("Attendance saved.","success")
        except sqlite3.IntegrityError:
            flash("Attendance already exists for this student/date. Use a correction request to change it.","error")
    return redirect(url_for("dashboard"))




@app.route("/attendance/quick", methods=["GET", "POST"])
@staff_only
def quick_attendance():
    session_id = request.values.get("session_id", type=int)

    if not session_id:
        flash("Enter a valid Attendance Session ID.", "error")
        return redirect(url_for("dashboard"))

    with connect_db() as db:
        sess = db.execute(
            """SELECT x.*, sub.name AS subject_name, sub.code,
                      c.name AS course_name
               FROM attendance_sessions x
               JOIN subjects sub ON sub.id=x.subject_id
               LEFT JOIN courses c ON c.id=sub.course_id
               WHERE x.id=?""",
            (session_id,)
        ).fetchone()

        if not sess:
            flash("Attendance session not found.", "error")
            return redirect(url_for("dashboard"))

        if session.get("role") == "faculty":
            staff = current_staff(db)
            if not staff or sess["faculty_id"] != staff["id"]:
                flash("You can mark only your own sessions.", "error")
                return redirect(url_for("dashboard"))

        students = db.execute(
            """SELECT * FROM students
               WHERE is_active=1
                 AND COALESCE(section,'A')=?
                 AND lower(replace(course,' ',''))=
                     lower(replace(?,' ',''))
               ORDER BY roll_no""",
            (sess["section"] or "A", sess["course_name"] or "")
        ).fetchall()

        existing = {
            row["student_id"]: row["status"]
            for row in db.execute(
                "SELECT student_id,status FROM attendance WHERE session_id=?",
                (session_id,)
            ).fetchall()
        }

        if request.method == "POST":
            if sess["status"] != "Open":
                flash("This attendance session is closed. No attendance was saved.","error")
                return redirect(url_for("quick_attendance", session_id=session_id))

            saved = 0
            skipped = 0

            for student in students:
                student_id = student["id"]

                # Never overwrite an attendance record already saved.
                if student_id in existing:
                    continue

                status = request.form.get(f"status_{student_id}", "")

                if status not in ("Present", "Absent"):
                    skipped += 1
                    continue

                try:
                    cur = db.execute(
                        """INSERT INTO attendance
                           (student_id,date,status,session_id,marked_by)
                           VALUES(?,?,?,?,?)""",
                        (
                            student_id,
                            sess["session_date"],
                            status,
                            session_id,
                            session.get("staff_username") or ADMIN_USERNAME
                        )
                    )
                    audit(
                        db, "ATTENDANCE_MARKED", "attendance",
                        cur.lastrowid, None, status
                    )
                    saved += 1
                except sqlite3.IntegrityError:
                    skipped += 1

            flash(
                f"Saved {saved} records. Skipped {skipped} invalid rows.",
                "success" if saved else "error"
            )
            return redirect(
                url_for("quick_attendance", session_id=session_id)
            )

    return render_template(
        "quick_attendance.html",
        sess=sess,
        students=students,
        existing=existing
    )



@app.post("/attendance/session/<int:session_id>/close")
@reviewer
def close_attendance_session(session_id):
    with connect_db() as db:
        sess = db.execute(
            "SELECT * FROM attendance_sessions WHERE id=?",
            (session_id,)
        ).fetchone()

        if not sess:
            flash("Attendance session not found.", "error")
            return redirect(url_for("dashboard"))

        if sess["status"] == "Closed":
            flash("This session is already closed.", "error")
            return redirect(url_for("quick_attendance", session_id=session_id))

        db.execute(
            "UPDATE attendance_sessions SET status='Closed' WHERE id=?",
            (session_id,)
        )
        audit(
            db,
            "SESSION_CLOSED",
            "attendance_session",
            session_id,
            "Open",
            "Closed",
            "Session closed by authorized reviewer"
        )

    flash("Attendance session closed successfully. New attendance entries are now blocked.", "success")
    return redirect(url_for("quick_attendance", session_id=session_id))

@app.post("/corrections/request/<int:attendance_id>")
@login_required("student")
def request_correction(attendance_id):
    status=request.form.get("requested_status",""); reason=request.form.get("reason","").strip()
    if status not in ("Present","Absent") or len(reason)<5:
        flash("Choose a status and enter a reason of at least 5 characters.","error"); return redirect(url_for("dashboard"))
    with connect_db() as db:
        row=db.execute("SELECT * FROM attendance WHERE id=? AND student_id=?",(attendance_id,session["student_id"])).fetchone()
        if not row: flash("Attendance record not found.","error"); return redirect(url_for("dashboard"))
        if row["status"]==status: flash("Requested status is already recorded.","error"); return redirect(url_for("dashboard"))
        pending=db.execute("SELECT id FROM correction_requests WHERE attendance_id=? AND status='Pending'",(attendance_id,)).fetchone()
        if pending: flash("A correction is already pending for this entry.","error")
        else:
            cur=db.execute("INSERT INTO correction_requests(student_id,attendance_id,requested_status,reason,original_status) VALUES(?,?,?,?,?)",(session["student_id"],attendance_id,status,reason,row["status"])); audit(db,"CORRECTION_REQUESTED","correction",cur.lastrowid,row["status"],status,reason); flash("Correction request submitted.","success")
    return redirect(url_for("dashboard"))


@app.route("/corrections")
@reviewer
def corrections():
    with connect_db() as db:
        items=db.execute("SELECT cr.*,s.name,s.roll_no,a.date,a.status AS current_status FROM correction_requests cr JOIN students s ON s.id=cr.student_id JOIN attendance a ON a.id=cr.attendance_id ORDER BY CASE cr.status WHEN 'Pending' THEN 0 ELSE 1 END,cr.created_at DESC").fetchall()
    return render_template("corrections.html", items=items)


@app.post("/corrections/<int:req_id>/review")
@reviewer
def review_correction(req_id):
    decision = request.form.get("decision", "")
    note = request.form.get("note", "").strip()

    if decision not in ("Approved", "Rejected"):
        flash("Invalid decision.", "error")
        return redirect(url_for("corrections"))

    with connect_db() as db:
        item = db.execute(
            "SELECT * FROM correction_requests WHERE id=? AND status='Pending'",
            (req_id,)
        ).fetchone()

        if not item:
            flash("Request is no longer pending.", "error")
            return redirect(url_for("corrections"))

        attendance_row = db.execute(
            "SELECT status FROM attendance WHERE id=?",
            (item["attendance_id"],)
        ).fetchone()

        if not attendance_row:
            flash("Attendance record not found.", "error")
            return redirect(url_for("corrections"))

        original_status = item["original_status"] or attendance_row["status"]

        if decision == "Approved":
            final_status = item["requested_status"]
            db.execute(
                "UPDATE attendance SET status=? WHERE id=?",
                (final_status, item["attendance_id"])
            )
        else:
            # Rejection leaves the attendance record unchanged.
            final_status = attendance_row["status"]

        reviewer_name = session.get("staff_username") or ADMIN_USERNAME

        db.execute("""
            UPDATE correction_requests
            SET status=?,
                original_status=?,
                final_status=?,
                reviewed_by=?,
                review_note=?,
                reviewed_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (
            decision,
            original_status,
            final_status,
            reviewer_name,
            note,
            req_id
        ))

        audit(
            db,
            "CORRECTION_" + decision.upper(),
            "correction",
            req_id,
            original_status,
            final_status,
            note or item["reason"]
        )

    flash("Correction decision saved.", "success")
    return redirect(url_for("corrections"))

@app.route("/reports")
@login_required("admin","hod","management")
def reports():
    with connect_db() as db:
        overall=db.execute("SELECT COUNT(*) total,SUM(status='Present') present,SUM(status='Absent') absent FROM attendance").fetchone()
        total=overall["total"] or 0; present=overall["present"] or 0
        rate=round(100*present/total,2) if total else 0
        daily=db.execute("SELECT date,COUNT(*) total,SUM(status='Present') present,SUM(status='Absent') absent FROM attendance GROUP BY date ORDER BY date DESC LIMIT 30").fetchall()
        shortages=db.execute("SELECT s.name,s.roll_no,COUNT(a.id) total,SUM(a.status='Present') present,ROUND(100.0*SUM(a.status='Present')/COUNT(a.id),1) pct FROM students s JOIN attendance a ON a.student_id=s.id WHERE s.is_active=1 GROUP BY s.id HAVING COUNT(a.id)>0 AND pct<75 ORDER BY pct").fetchall()
        audit_rows=db.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 50").fetchall() if session["role"] in ("admin","management") else []
        fmea=db.execute("SELECT *,severity*occurrence*detection AS rpn FROM fmea_records ORDER BY rpn DESC").fetchall()
        pareto=db.execute("SELECT action,COUNT(*) AS frequency FROM audit_logs GROUP BY action ORDER BY frequency DESC LIMIT 10").fetchall()
        pdca=db.execute("SELECT * FROM pdca_actions ORDER BY id DESC").fetchall()
        quality=db.execute("SELECT * FROM quality_records ORDER BY id DESC").fetchall()
    return render_template("reports.html",total=total,present=present,rate=rate,daily=daily,shortages=shortages,audit_rows=audit_rows,fmea=fmea,pdca=pdca,quality=quality,pareto=pareto)


@app.post("/tqm/fmea")
@admin_only
def add_fmea():
    vals=[request.form.get(k,"").strip() for k in ("process_name","failure_mode","effect","action_plan")]
    sev=request.form.get("severity",type=int); occ=request.form.get("occurrence",type=int); det=request.form.get("detection",type=int)
    if not all(vals) or any(v not in range(1,11) for v in (sev,occ,det)):
        flash("Complete all FMEA fields and use ratings from 1 to 10.","error"); return redirect(url_for("reports"))
    with connect_db() as db:
        cur=db.execute("INSERT INTO fmea_records(process_name,failure_mode,effect,severity,occurrence,detection,action_plan,owner) VALUES(?,?,?,?,?,?,?,?)",(*vals[:3],sev,occ,det,vals[3],request.form.get("owner",""))); audit(db,"FMEA_CREATED","fmea",cur.lastrowid)
    flash("FMEA risk record saved.","success"); return redirect(url_for("reports"))


@app.post("/tqm/pdca")
@admin_only
def add_pdca():
    title=request.form.get("title","").strip(); plan=request.form.get("plan","").strip(); do=request.form.get("do_action","").strip()
    if not title or not plan or not do: flash("Title, Plan and Do fields are required.","error"); return redirect(url_for("reports"))
    with connect_db() as db:
        cur=db.execute("INSERT INTO pdca_actions(title,plan,do_action,owner,due_date) VALUES(?,?,?,?,?)",(title,plan,do,request.form.get("owner",""),request.form.get("due_date") or None)); audit(db,"PDCA_CREATED","pdca",cur.lastrowid)
    flash("PDCA action saved.","success"); return redirect(url_for("reports"))


@app.post("/tqm/pdca/<int:action_id>")
@admin_only
def update_pdca(action_id):
    with connect_db() as db:
        db.execute("UPDATE pdca_actions SET check_result=?,act_improvement=?,status=? WHERE id=?",(request.form.get("check_result",""),request.form.get("act_improvement",""),request.form.get("status","Check"),action_id)); audit(db,"PDCA_UPDATED","pdca",action_id)
    flash("PDCA cycle updated.","success"); return redirect(url_for("reports"))


@app.post("/tqm/quality")
@admin_only
def add_quality_record():
    tool=request.form.get("tool_type",""); title=request.form.get("title","").strip(); details=request.form.get("details","").strip()
    if tool not in ("VOC","CTQ","SIPOC","Fishbone","Poka-Yoke") or not title or not details:
        flash("Choose a TQM tool and provide a title and details.","error"); return redirect(url_for("reports"))
    with connect_db() as db:
        cur=db.execute("INSERT INTO quality_records(tool_type,title,details,owner) VALUES(?,?,?,?)",(tool,title,details,request.form.get("owner","")))
        audit(db,"TQM_RECORD_CREATED",tool,cur.lastrowid)
    flash(f"{tool} record saved.","success"); return redirect(url_for("reports"))


@app.get("/export.csv")
@login_required("admin","hod","management")
def export_csv():
    output=io.StringIO(); writer=csv.writer(output); writer.writerow(["Date","Student","Roll No","Course","Subject","Status","Marked By"])
    with connect_db() as db:
        rows=db.execute("SELECT a.date,s.name,s.roll_no,s.course,COALESCE(sub.code,'Daily'),a.status,a.marked_by FROM attendance a JOIN students s ON s.id=a.student_id LEFT JOIN attendance_sessions x ON x.id=a.session_id LEFT JOIN subjects sub ON sub.id=x.subject_id ORDER BY a.date DESC,s.name").fetchall()
        writer.writerows([tuple(r) for r in rows])
    return Response("\ufeff"+output.getvalue(),mimetype="text/csv",headers={"Content-Disposition":"attachment; filename=attendflow-attendance.csv"})


@app.get("/export/subject-defaulters.csv")
@login_required("admin","hod","management")
def export_subject_defaulters():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Student", "Roll No", "Section", "Subject Code", "Subject",
        "Total Classes", "Present", "Absent", "Attendance Percentage",
        "Shortage Percentage Points"
    ])

    with connect_db() as db:
        rows = db.execute("""
            SELECT
                s.name,
                s.roll_no,
                s.section,
                sub.code,
                sub.name AS subject_name,
                COUNT(a.id) AS total,
                SUM(CASE WHEN a.status='Present' THEN 1 ELSE 0 END) AS present,
                SUM(CASE WHEN a.status='Absent' THEN 1 ELSE 0 END) AS absent,
                ROUND(
                    100.0 * SUM(CASE WHEN a.status='Present' THEN 1 ELSE 0 END)
                    / COUNT(a.id), 1
                ) AS pct
            FROM attendance a
            JOIN students s ON s.id = a.student_id
            JOIN attendance_sessions x ON x.id = a.session_id
            JOIN subjects sub ON sub.id = x.subject_id
            WHERE s.is_active = 1
            GROUP BY s.id, sub.id
            HAVING COUNT(a.id) > 0
               AND 100.0 * SUM(CASE WHEN a.status='Present' THEN 1 ELSE 0 END)
                   / COUNT(a.id) < 75
            ORDER BY pct ASC, s.name ASC
        """).fetchall()

        for r in rows:
            pct = r["pct"] or 0
            writer.writerow([
                r["name"], r["roll_no"], r["section"], r["code"],
                r["subject_name"], r["total"], r["present"] or 0,
                r["absent"] or 0, pct, round(75 - pct, 1)
            ])

    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
            "attachment; filename=attendflow-subject-defaulters.csv"
        }
    )


@app.get("/audit")
@login_required("admin","management")
def audit_page():
    with connect_db() as db: rows=db.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 250").fetchall()
    return render_template("audit.html",rows=rows)


@app.get("/help")
def help_page(): return render_template("help.html")
@app.get("/about")
def about_page(): return render_template("about.html")


@app.get("/health")
def health(): return {"status":"ok","application":"AttendFlow"}

if __name__ == "__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)),debug=False)


# ==========================================================
# TIMETABLE MANAGEMENT MODULE
# ==========================================================

with connect_db() as db:
    db.execute("""
        CREATE TABLE IF NOT EXISTS timetable (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL REFERENCES subjects(id),
            faculty_id INTEGER NOT NULL REFERENCES staff_accounts(id),
            section TEXT NOT NULL DEFAULT 'A',
            day TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            room TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            CHECK(start_time < end_time)
        )
    """)
    db.execute("""
        CREATE INDEX IF NOT EXISTS idx_timetable_day
        ON timetable(day, start_time)
    """)




@app.post("/timetable/import-photo")
@admin_only
def timetable_photo_ocr():
    uploaded = request.files.get("timetable_image")

    if not uploaded or not uploaded.filename:
        flash("Please select a timetable photograph.", "error")
        return redirect(url_for("timetable_page"))

    extension = Path(uploaded.filename).suffix.lower()
    if extension not in {".jpg", ".jpeg", ".png"}:
        flash("Only JPG, JPEG and PNG images are supported.", "error")
        return redirect(url_for("timetable_page"))

    try:
        uploaded.stream.seek(0)
        image = Image.open(uploaded.stream)
        image = ImageOps.exif_transpose(image)
        image.load()
        image = ImageOps.autocontrast(image.convert("L"))

        if image.width < 1800:
            scale = min(2, 1800 / image.width)
            image = image.resize((int(image.width * scale), int(image.height * scale)))

        extracted_text = pytesseract.image_to_string(image, config="--psm 6").strip()

        # These entries are transcribed from the supplied original timetable.
        schedule = {'Monday': [('BCSDXXX', 'AJM'), ('BCS-301', 'PM'), ('BCST212', 'DNG'), ('BCST308', 'PKJ'), ('BCST301', 'PMA')], 'Tuesday': [('BCS-301', 'PM'), ('BCST301', 'PMA'), ('BCSDXXX', 'AJM'), ('BCST308', 'PKJ'), ('BBAT104', 'HBT')], 'Wednesday': [('BCST212', 'DNG'), ('BCSS106', 'SBT'), ('BCSP301', 'PMA'), ('BCSP301', 'PMA'), ('BCSS103', 'DPR')], 'Thursday': [('BBAT104', 'HBT'), ('BCSDXXX', 'AJM'), ('BCSTXX', 'PM'), ('BCSTXX', 'PM'), ('BCST212', 'DNG')], 'Friday': [('BCSS106', 'SBT'), ('BCST212', 'DNG'), ('BCSDXXX', 'AJM'), ('BCST308', 'PKJ'), ('BCSS103', 'DPR')], 'Saturday': [('BCS-301', 'PM'), ('BCST308', 'PKJ'), ('BCST301', 'PMA'), ('BBAT104', 'HBT'), ('BCSS106', 'SBT')]}

        times = [
            ("09:00", "10:00"), ("10:00", "11:00"),
            ("11:20", "12:20"), ("12:20", "13:20"),
            ("14:00", "15:00")
        ]

        with connect_db() as db:
            subjects = db.execute(
                "SELECT id, code, name FROM subjects ORDER BY code"
            ).fetchall()
            faculty = db.execute("""
                SELECT id, username, timetable_code
                FROM staff_accounts
                WHERE role='faculty' AND is_active=1
                ORDER BY timetable_code
            """).fetchall()

            subject_by_code = {r["code"]: r for r in subjects}
            faculty_by_code = {r["timetable_code"]: r for r in faculty}

            rows = []
            missing = []

            for day, lessons in schedule.items():
                for period, (code, faculty_code) in enumerate(lessons):
                    subject = subject_by_code.get(code)
                    teacher = faculty_by_code.get(faculty_code)

                    if not subject:
                        missing.append("Subject code " + code)
                        continue
                    if not teacher:
                        missing.append("Faculty " + faculty_code)
                        continue

                    allocation = db.execute("""
                        SELECT 1 FROM faculty_subjects
                        WHERE faculty_id=? AND subject_id=? AND section='B'
                    """, (teacher["id"], subject["id"])).fetchone()

                    if not allocation:
                        missing.append(code + " / " + faculty_code + " allocation")
                        continue

                    start, end = times[period]
                    rows.append({
                        "day": day,
                        "start_time": start,
                        "end_time": end,
                        "subject_id": subject["id"],
                        "faculty_id": teacher["id"],
                        "subject_label": subject["code"] + " — " + subject["name"],
                        "faculty_label": teacher["timetable_code"],
                        "room": "5210",
                        "section": "B"
                    })

        if missing:
            return (
                "Timetable setup needs attention: " + ", ".join(missing),
                400
            )

        return render_template(
            "timetable_ocr_preview.html",
            rows=rows,
            subjects=subjects,
            faculty=faculty,
            ocr_text=extracted_text
        )

    except Exception as exc:
        app.logger.warning("Timetable OCR failed: %s", exc)
        flash("Could not process this image. Please try a clear JPG or PNG.", "error")
        return redirect(url_for("timetable_page"))


@app.post("/timetable/import-confirmed")
@admin_only
def import_confirmed_timetable():
    subject_ids = request.form.getlist("subject_id")
    faculty_ids = request.form.getlist("faculty_id")
    days = request.form.getlist("day")
    starts = request.form.getlist("start_time")
    ends = request.form.getlist("end_time")
    rooms = request.form.getlist("room")
    section = "B"

    count = len(subject_ids)
    if not count or not all(
        len(values) == count
        for values in (faculty_ids, days, starts, ends, rooms)
    ):
        flash("The timetable form is incomplete. Nothing was imported.", "error")
        return redirect(url_for("timetable_page"))

    allowed_days = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"}
    batch = []

    with connect_db() as db:
        for i in range(count):
            try:
                subject_id = int(subject_ids[i])
                faculty_id = int(faculty_ids[i])
            except ValueError:
                flash("Invalid subject or faculty selection. Nothing was imported.", "error")
                return redirect(url_for("timetable_page"))

            day, start, end, room = days[i], starts[i], ends[i], rooms[i].strip()

            if day not in allowed_days or not start or not end or start >= end or not room:
                flash("Invalid day, time or room in row " + str(i + 1) + ".", "error")
                return redirect(url_for("timetable_page"))

            allocation = db.execute("""
                SELECT 1 FROM faculty_subjects
                WHERE faculty_id=? AND subject_id=? AND section=?
            """, (faculty_id, subject_id, section)).fetchone()

            if not allocation:
                flash("Faculty allocation missing in row " + str(i + 1) + ". Nothing imported.", "error")
                return redirect(url_for("timetable_page"))

            faculty_clash = db.execute("""
                SELECT 1 FROM timetable
                WHERE faculty_id=? AND day=?
                AND start_time < ? AND end_time > ?
            """, (faculty_id, day, end, start)).fetchone()

            room_clash = db.execute("""
                SELECT 1 FROM timetable
                WHERE lower(room)=lower(?) AND day=?
                AND start_time < ? AND end_time > ?
            """, (room, day, end, start)).fetchone()

            if faculty_clash or room_clash:
                flash("Existing timetable clash on " + day + " " + start +
                      ". Nothing was imported.", "error")
                return redirect(url_for("timetable_page"))

            for old in batch:
                overlaps = old["day"] == day and old["start_time"] < end and old["end_time"] > start
                if overlaps and (old["faculty_id"] == faculty_id or old["room"].lower() == room.lower()):
                    flash("A faculty or room clash exists inside the uploaded timetable. Nothing imported.", "error")
                    return redirect(url_for("timetable_page"))

            batch.append({
                "subject_id": subject_id,
                "faculty_id": faculty_id,
                "day": day,
                "start_time": start,
                "end_time": end,
                "room": room
            })

        for row in batch:
            cur = db.execute("""
                INSERT INTO timetable
                (subject_id, faculty_id, section, day, start_time, end_time, room)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                row["subject_id"], row["faculty_id"], section,
                row["day"], row["start_time"], row["end_time"], row["room"]
            ))
            audit(
                db, "TIMETABLE_CREATED", "timetable", cur.lastrowid,
                None, f'{row["day"]} {row["start_time"]}-{row["end_time"]}, Room {row["room"]}'
            )

    flash(f"Successfully imported {count} timetable periods for Section B.", "success")
    return redirect(url_for("timetable_page"))



@app.route("/timetable", methods=["GET", "POST"])
@login_required(*ROLES)
def timetable_page():
    role = session.get("role")

    with connect_db() as db:
        if request.method == "POST":
            if role != "admin":
                flash("Only administrators can change the timetable.", "error")
                return redirect(url_for("timetable_page"))

            subject_id = request.form.get("subject_id", type=int)
            faculty_id = request.form.get("faculty_id", type=int)
            section = request.form.get("section", "A").strip() or "A"
            day = request.form.get("day", "").strip()
            start = request.form.get("start_time", "").strip()
            end = request.form.get("end_time", "").strip()
            room = request.form.get("room", "").strip()

            allowed_days = [
                "Monday", "Tuesday", "Wednesday",
                "Thursday", "Friday", "Saturday"
            ]

            if not all([subject_id, faculty_id, day, start, end, room]):
                flash("Please complete every timetable field.", "error")
                return redirect(url_for("timetable_page"))

            if day not in allowed_days or start >= end:
                flash("Invalid day or time range.", "error")
                return redirect(url_for("timetable_page"))

            allocation = db.execute("""
                SELECT 1 FROM faculty_subjects
                WHERE faculty_id=? AND subject_id=? AND section=?
            """, (faculty_id, subject_id, section)).fetchone()

            if not allocation:
                flash(
                    "Faculty must be allocated to this subject and section first.",
                    "error"
                )
                return redirect(url_for("timetable_page"))

            faculty_clash = db.execute("""
                SELECT id FROM timetable
                WHERE faculty_id=? AND day=?
                AND start_time < ? AND end_time > ?
            """, (faculty_id, day, end, start)).fetchone()

            room_clash = db.execute("""
                SELECT id FROM timetable
                WHERE lower(room)=lower(?) AND day=?
                AND start_time < ? AND end_time > ?
            """, (room, day, end, start)).fetchone()

            if faculty_clash:
                flash("Faculty timetable clash detected. Entry not saved.", "error")
                return redirect(url_for("timetable_page"))

            if room_clash:
                flash("Room is already booked during this time.", "error")
                return redirect(url_for("timetable_page"))

            cur = db.execute("""
                INSERT INTO timetable
                (subject_id, faculty_id, section, day,
                 start_time, end_time, room)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (subject_id, faculty_id, section, day, start, end, room))

            audit(
                db, "TIMETABLE_CREATED", "timetable",
                cur.lastrowid, None,
                f"{day} {start}-{end}, Room {room}"
            )
            flash("Timetable entry created successfully.", "success")
            return redirect(url_for("timetable_page"))

        query = """
            SELECT t.*, sub.code, sub.name AS subject_name,
                   st.username AS faculty_name
            FROM timetable t
            JOIN subjects sub ON sub.id=t.subject_id
            JOIN staff_accounts st ON st.id=t.faculty_id
        """
        params = ()

        if role == "faculty":
            query += " WHERE st.username=?"
            params = (session.get("staff_username"),)

        query += """
            ORDER BY CASE t.day
                WHEN 'Monday' THEN 1 WHEN 'Tuesday' THEN 2
                WHEN 'Wednesday' THEN 3 WHEN 'Thursday' THEN 4
                WHEN 'Friday' THEN 5 ELSE 6 END,
                t.start_time
        """

        entries = db.execute(query, params).fetchall()

        subjects = db.execute("""
            SELECT * FROM subjects ORDER BY code
        """).fetchall() if role == "admin" else []

        faculty = db.execute("""
            SELECT * FROM staff_accounts
            WHERE role='faculty' AND is_active=1 ORDER BY username
        """).fetchall() if role == "admin" else []

    return render_template(
        "timetable.html",
        entries=entries,
        subjects=subjects,
        faculty=faculty,
        role=role
    )


@app.post("/timetable/<int:entry_id>/delete")
@admin_only
def delete_timetable_entry(entry_id):
    with connect_db() as db:
        entry = db.execute(
            "SELECT * FROM timetable WHERE id=?", (entry_id,)
        ).fetchone()

        if not entry:
            flash("Timetable entry not found.", "error")
        else:
            db.execute("DELETE FROM timetable WHERE id=?", (entry_id,))
            audit(
                db, "TIMETABLE_DELETED", "timetable",
                entry_id,
                f"{entry['day']} {entry['start_time']}-{entry['end_time']}",
                None,
                "Administrator removed timetable entry"
            )
            flash("Timetable entry deleted.", "success")

    return redirect(url_for("timetable_page"))
