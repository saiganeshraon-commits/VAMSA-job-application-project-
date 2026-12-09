import unittest
from werkzeug.security import generate_password_hash, check_password_hash
from app import create_app
from config import TestConfig
from backend.database import init_db, get_db

class TestCandidateAuth(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            init_db()
            db = get_db()
            db.execute("DELETE FROM candidates")
            db.execute("DELETE FROM applications")
            db.commit()

    def tearDown(self):
        with self.app.app_context():
            from backend.database import close_db
            close_db()

    def test_candidate_entry_point_renders_application_form(self):
        """Visiting / without auth renders the VAMSA Job Application Form directly, not a candidate login page."""
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"VAMSA Application Portal", resp.data)
        self.assertIn(b"Job Application Form", resp.data)
        self.assertNotIn(b"Candidate Login", resp.data)

    def test_login_route_redirects_away_from_login_page(self):
        """Visiting GET /login does not render a login page; it redirects to the application form."""
        resp = self.client.get("/login", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"VAMSA Application Portal", resp.data)
        self.assertNotIn(b"Candidate Login", resp.data)

    def test_register_page_renders_without_login_tabs(self):
        """Visiting /register renders clean registration form with VAMSA branding and no login tab."""
        resp = self.client.get("/register")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"VAMSA", resp.data)
        self.assertIn(b"Create Your Candidate Account", resp.data)
        self.assertNotIn(b"Candidate Login", resp.data)

    def test_candidate_registration_success(self):
        """Candidate can register with unique mobile and valid password."""
        data = {
            "full_name": "Rohan Deshmukh",
            "mobile": "9876543210",
            "email": "rohan@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!"
        }
        resp = self.client.post("/register", data=data, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Account created successfully", resp.data)
        self.assertIn(b"Rohan Deshmukh", resp.data)

        with self.app.app_context():
            db = get_db()
            cand = db.execute("SELECT * FROM candidates WHERE mobile = '9876543210'").fetchone()
            self.assertIsNotNone(cand)
            self.assertEqual(cand["full_name"], "Rohan Deshmukh")
            self.assertTrue(check_password_hash(cand["password_hash"], "Password123!"))

    def test_candidate_duplicate_mobile_rejection(self):
        """Duplicate mobile numbers with wrong password are rejected."""
        with self.app.app_context():
            db = get_db()
            db.execute(
                "INSERT INTO candidates (full_name, mobile, password_hash) VALUES (?, ?, ?)",
                ("Existing User", "9876543210", generate_password_hash("Pass123!"))
            )
            db.commit()

        data = {
            "full_name": "Duplicate User",
            "mobile": "9876543210",
            "password": "WrongPassword123!",
            "confirm_password": "WrongPassword123!"
        }
        resp = self.client.post("/register", data=data, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"already exists", resp.data)

    def test_candidate_login_success(self):
        """Candidate can authenticate securely with registered mobile and password via POST."""
        with self.app.app_context():
            db = get_db()
            db.execute(
                "INSERT INTO candidates (full_name, mobile, password_hash) VALUES (?, ?, ?)",
                ("Kavita Nair", "9812345678", generate_password_hash("SecretPass123!"))
            )
            db.commit()

        resp = self.client.post("/login", data={
            "mobile": "9812345678",
            "password": "SecretPass123!"
        }, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Welcome back, Kavita Nair", resp.data)

    def test_candidate_login_invalid_password(self):
        """Login failure with invalid password."""
        with self.app.app_context():
            db = get_db()
            db.execute(
                "INSERT INTO candidates (full_name, mobile, password_hash) VALUES (?, ?, ?)",
                ("Kavita Nair", "9812345678", generate_password_hash("SecretPass123!"))
            )
            db.commit()

        resp = self.client.post("/login", data={
            "mobile": "9812345678",
            "password": "WrongPassword!"
        }, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Invalid mobile number or password", resp.data)

    def test_candidate_logout(self):
        """Candidate can sign out, session is cleared, and unauthenticated dashboard access is blocked."""
        with self.app.app_context():
            db = get_db()
            cursor = db.execute(
                "INSERT INTO candidates (full_name, mobile, password_hash) VALUES (?, ?, ?)",
                ("Kavita Nair", "9812345678", generate_password_hash("SecretPass123!"))
            )
            cid = cursor.lastrowid
            db.commit()

        with self.client.session_transaction() as sess:
            sess["candidate_id"] = cid
            sess["candidate_mobile"] = "9812345678"
            sess["candidate_name"] = "Kavita Nair"
            sess["is_candidate"] = True

        resp = self.client.get("/logout", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"You have been signed out", resp.data)

        # Unauthenticated dashboard access should be blocked and protected
        dash_resp = self.client.get("/dashboard", follow_redirects=True)
        self.assertIn(b"Please create an account", dash_resp.data)

    def test_suspended_register_blocked_open_redirect_and_deleted_auto_logout(self):
        """Suspended accounts cannot bypass via /register; logins block external redirects; deleted users auto-logout."""
        with self.app.app_context():
            db = get_db()
            cursor = db.execute(
                "INSERT INTO candidates (full_name, mobile, password_hash, status) VALUES (?, ?, ?, 'Suspended')",
                ("Suspended User", "9800011122", generate_password_hash("SecretPass123!"))
            )
            susp_id = cursor.lastrowid
            db.commit()

        # 1. Suspended user blocked on /register even with matching password
        resp_susp = self.client.post("/register", data={
            "full_name": "Suspended User",
            "mobile": "9800011122",
            "password": "SecretPass123!",
            "confirm_password": "SecretPass123!"
        }, follow_redirects=True)
        self.assertEqual(resp_susp.status_code, 200)
        self.assertIn(b"suspended", resp_susp.data.lower())
        with self.client.session_transaction() as sess:
            self.assertIsNone(sess.get("candidate_id"))

        # 2. Reactivate and verify open redirect protection on /login
        with self.app.app_context():
            db = get_db()
            db.execute("UPDATE candidates SET status = 'Active' WHERE id = ?", (susp_id,))
            db.commit()

        resp_redir = self.client.post("/login?next=https://evil.example/trap", data={
            "mobile": "9800011122",
            "password": "SecretPass123!"
        }, follow_redirects=False)
        self.assertEqual(resp_redir.status_code, 302)
        self.assertEqual(resp_redir.headers["Location"], "/dashboard/overview")

        # 3. Delete account while logged in -> automatically logged out cleanly with no crash or loop
        with self.app.app_context():
            db = get_db()
            db.execute("DELETE FROM candidates WHERE id = ?", (susp_id,))
            db.commit()

        from urllib.parse import urlparse
        for endpoint in ("/dashboard", "/dashboard/application", "/dashboard/profile", "/dashboard/status", "/login"):
            r = self.client.get(endpoint, follow_redirects=False)
            self.assertEqual(r.status_code, 302)
            redir_path = urlparse(r.headers.get("Location", "")).path
            self.assertIn(redir_path, ("/register", "/", "/apply"))
            with self.client.session_transaction() as sess:
                self.assertIsNone(sess.get("candidate_id"))

if __name__ == "__main__":
    unittest.main()
