import unittest
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
from app import create_app
from config import TestConfig
from backend.database import init_db, get_db
from backend.otp_service import create_and_dispatch_otp, verify_otp_submission

class TestWhatsAppOTP(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            init_db()
            db = get_db()
            db.execute("DELETE FROM application_status_history")
            db.execute("DELETE FROM applications")
            db.execute("DELETE FROM password_reset_otps")
            db.execute("DELETE FROM candidates")
            db.commit()

            cursor = db.execute(
                "INSERT INTO candidates (full_name, mobile, password_hash) VALUES (?, ?, ?)",
                ("Sameer Khan", "9123456780", generate_password_hash("OldPassword123!"))
            )
            self.cand_id = cursor.lastrowid
            db.commit()

    def tearDown(self):
        with self.app.app_context():
            from backend.database import close_db
            close_db()

    def test_otp_generation_and_storage(self):
        """OTP is generated, hashed, and stored in password_reset_otps."""
        with self.app.app_context():
            res = create_and_dispatch_otp("9123456780")
            self.assertTrue(res["success"])
            self.assertTrue(res["is_dev"])  # Development mode
            self.assertIsNotNone(res["dev_otp"])
            self.assertEqual(len(res["dev_otp"]), 6)

            db = get_db()
            otp_row = db.execute("SELECT * FROM password_reset_otps WHERE mobile = '9123456780'").fetchone()
            self.assertIsNotNone(otp_row)
            self.assertTrue(check_password_hash(otp_row["otp_hash"], res["dev_otp"]))
            self.assertEqual(otp_row["attempts"], 0)
            self.assertEqual(otp_row["used"], 0)

    def test_otp_verification_success_and_failure(self):
        """OTP verification succeeds with right code and fails with wrong code."""
        with self.app.app_context():
            res = create_and_dispatch_otp("9123456780")
            valid_otp = res["dev_otp"]

            # Incorrect attempt
            ok, msg = verify_otp_submission("9123456780", "000000")
            self.assertFalse(ok)
            self.assertIn("Invalid OTP", msg)

            # Correct attempt
            ok, msg = verify_otp_submission("9123456780", valid_otp)
            self.assertTrue(ok)

            # Reusing same OTP should fail (used = 1)
            ok, msg = verify_otp_submission("9123456780", valid_otp)
            self.assertFalse(ok)

    def test_otp_expiry(self):
        """Expired OTP is rejected."""
        with self.app.app_context():
            db = get_db()
            expired_time = datetime.now() - timedelta(minutes=10)
            db.execute("""
                INSERT INTO password_reset_otps (mobile, otp_hash, expires_at, attempts, used, created_at)
                VALUES ('9123456780', ?, ?, 0, 0, ?)
            """, (generate_password_hash("123456"), expired_time, expired_time))
            db.commit()

            ok, msg = verify_otp_submission("9123456780", "123456")
            self.assertFalse(ok)
            self.assertIn("expired", msg.lower())

    def test_forgot_password_inaccessible_and_no_login_links(self):
        """Forgot password endpoints return 404 and auth page has no forgot password links."""
        # Step 1: Verify auth page does not have Forgot Password link
        auth_resp = self.client.get("/")
        self.assertNotIn(b"Forgot Password?", auth_resp.data)
        self.assertNotIn(b"forgot-password", auth_resp.data)

        login_resp = self.client.get("/login")
        self.assertNotIn(b"Forgot Password?", login_resp.data)
        self.assertNotIn(b"forgot-password", login_resp.data)

        # Step 2: Verify forgot password routes return 404 (inaccessible)
        resp1 = self.client.get("/forgot-password")
        self.assertEqual(resp1.status_code, 404)

        resp2 = self.client.get("/verify-otp")
        self.assertEqual(resp2.status_code, 404)

        resp3 = self.client.get("/reset-password")
        self.assertEqual(resp3.status_code, 404)

if __name__ == "__main__":
    unittest.main()
