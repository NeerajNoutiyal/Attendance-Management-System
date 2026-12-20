import os
import tempfile
import unittest
from pathlib import Path
from werkzeug.security import generate_password_hash

os.environ["FLASK_SECRET_KEY"] = "test-only-secret"
os.environ["ADMIN_USERNAME"] = "testadmin"
os.environ["ADMIN_PASSWORD_HASH"] = generate_password_hash("AdminTest@123")
import app as application

class AttendFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        application.DB_PATH = Path(self.tmp.name) / "test.db"
        application.initialize_db()
        with application.connect_db() as db:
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
        application.app.config.update(TESTING=True)
        self.client = application.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def login(self, role="admin", user="testadmin", password="AdminTest@123"):
        return self.client.post("/login", data={"role": role, "user_id": user, "password": password}, follow_redirects=False)

    def test_login_page_loads(self):
        self.assertEqual(self.client.get("/login").status_code, 200)

    def test_dashboard_requires_login(self):
        response = self.client.get("/", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_admin_can_login_and_add_student_with_account(self):
        self.assertEqual(self.login().status_code, 302)
        response = self.client.post("/students/add", data={"name":"Test Student","roll_no":"T001","course":"B.Tech CSE","password":"Student@123"}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        with application.connect_db() as db:
            student = db.execute("SELECT * FROM students WHERE roll_no='T001'").fetchone()
            account = db.execute("SELECT * FROM student_accounts WHERE student_id=?", (student["id"],)).fetchone()
            self.assertIsNotNone(account)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM audit_logs WHERE action='STUDENT_CREATED'").fetchone()[0], 1)

    def test_faculty_cannot_add_student(self):
        with application.connect_db() as db:
            db.execute("INSERT INTO staff_accounts(username,password_hash,role) VALUES(?,?,?)", ("teacher", generate_password_hash("Teacher@123"), "faculty"))
        self.login("faculty", "teacher", "Teacher@123")
        response = self.client.post("/students/add", data={"name":"No","roll_no":"N001","course":"CSE"}, follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        with application.connect_db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM students").fetchone()[0], 0)

    def test_staff_login(self):
        with application.connect_db() as db:
            db.execute("INSERT INTO staff_accounts(username,password_hash,role) VALUES(?,?,?)", ("hoduser", generate_password_hash("HodPass@123"), "hod"))
        response = self.login("hod", "hoduser", "HodPass@123")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_logout(self):
        self.login()
        self.assertEqual(self.client.post("/logout").status_code, 302)

    def test_timetable_rejects_section_time_clash(self):
        with application.connect_db() as db:
            faculty1 = db.execute(
                "INSERT INTO staff_accounts(username,password_hash,role) VALUES(?,?,?)",
                ("faculty1", generate_password_hash("Faculty@123"), "faculty")
            ).lastrowid

            faculty2 = db.execute(
                "INSERT INTO staff_accounts(username,password_hash,role) VALUES(?,?,?)",
                ("faculty2", generate_password_hash("Faculty@123"), "faculty")
            ).lastrowid

            subject1 = db.execute(
                "INSERT INTO subjects(code,name) VALUES(?,?)",
                ("SUB001", "Subject One")
            ).lastrowid

            subject2 = db.execute(
                "INSERT INTO subjects(code,name) VALUES(?,?)",
                ("SUB002", "Subject Two")
            ).lastrowid

            db.execute(
                "INSERT INTO faculty_subjects(faculty_id,subject_id,section) VALUES(?,?,?)",
                (faculty1, subject1, "A")
            )
            db.execute(
                "INSERT INTO faculty_subjects(faculty_id,subject_id,section) VALUES(?,?,?)",
                (faculty2, subject2, "A")
            )

            db.execute("""
                INSERT INTO timetable
                (subject_id,faculty_id,section,day,start_time,end_time,room)
                VALUES(?,?,?,?,?,?,?)
            """, (subject1, faculty1, "A", "Monday", "10:00", "11:00", "Room 101"))

        self.login()

        response = self.client.post("/timetable", data={
            "subject_id": subject2,
            "faculty_id": faculty2,
            "section": "A",
            "day": "Monday",
            "start_time": "10:30",
            "end_time": "11:30",
            "room": "Room 202"
        }, follow_redirects=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Section already has a class", response.data)

        with application.connect_db() as db:
            count = db.execute("SELECT COUNT(*) FROM timetable").fetchone()[0]
            self.assertEqual(count, 1)

    def test_health(self):
        self.assertEqual(self.client.get("/health").json["status"], "ok")

if __name__ == "__main__":
    unittest.main()
