import os
import unittest
from werkzeug.security import generate_password_hash, check_password_hash
from app import create_app
from config import TestConfig
from backend.database import get_db, init_db

class TestAuth(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            init_db()
            db = get_db()
            db.execute("DELETE FROM admins")
            db.commit()
            db.execute(
                "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
                ("vamsa", generate_password_hash("vamsa@1234"))
            )
            db.commit()

    def tearDown(self):
        with self.app.app_context():
            from backend.database import close_db
            close_db()

    def test_password_hashing(self):
        password = "SecurePassword123!"
        hashed = generate_password_hash(password)
        self.assertTrue(check_password_hash(hashed, password))
        self.assertFalse(check_password_hash(hashed, "WrongPassword"))

    def test_admin_login_success(self):
        response = self.client.post("/admin/login", data={
            "username": "vamsa",
            "password": "vamsa@1234"
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Recruitment Dashboard", response.data)

    def test_admin_login_failure(self):
        response = self.client.post("/admin/login", data={
            "username": "vamsa",
            "password": "IncorrectPassword"
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Invalid administrator credentials", response.data)

    def test_admin_logout(self):
        self.client.post("/admin/login", data={
            "username": "vamsa",
            "password": "vamsa@1234"
        })
        resp = self.client.get("/admin/logout", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Sign In to Dashboard", resp.data)

    def test_admin_route_protection(self):
        # Unauthenticated access to dashboard should redirect to login
        resp = self.client.get("/admin/dashboard", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Recruiter Admin", resp.data)

    def test_admin_login_ui_no_default_credentials(self):
        """Admin login page must NOT display default credentials or hints."""
        resp = self.client.get("/admin/login")
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn(b"Default Credentials:", resp.data)
        self.assertNotIn(b"vamsa@1234", resp.data)
        self.assertNotIn(b"AdminPassword123!", resp.data)
        self.assertNotIn(b'placeholder="admin"', resp.data)
        self.assertNotIn(b'placeholder="vamsa"', resp.data)

    def test_admin_login_blocks_open_redirects(self):
        """Admin login must reject external or protocol-relative next URLs."""
        for evil in ("https://evil.example/phish", "//evil.example/phish", "/\\evil.example"):
            resp = self.client.post(
                f"/admin/login?next={evil}",
                data={"username": "vamsa", "password": "vamsa@1234"},
                follow_redirects=False,
            )
            self.assertEqual(resp.status_code, 302)
            self.assertEqual(resp.headers["Location"], "/admin/dashboard")
            self.client.get("/admin/logout")

if __name__ == "__main__":
    unittest.main()
