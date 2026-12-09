import io
import os
import unittest
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from app import create_app
from config import TestConfig
from backend.database import init_db, get_db

class TestCandidateDashboard(unittest.TestCase):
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
                "INSERT INTO candidates (full_name, mobile, email, password_hash) VALUES (?, ?, ?, ?)",
                ("Ananya Verma", "9988776655", "ananya@example.com", generate_password_hash("Password123!"))
            )
            self.cand_id = cursor.lastrowid
            db.commit()

        # Log in candidate
        with self.client.session_transaction() as sess:
            sess["candidate_id"] = self.cand_id
            sess["candidate_mobile"] = "9988776655"
            sess["candidate_name"] = "Ananya Verma"
            sess["is_candidate"] = True

    def tearDown(self):
        with self.app.app_context():
            from backend.database import close_db
            close_db()

    def test_dashboard_overview_metrics(self):
        """Dashboard overview renders candidate name, status, and completion %."""
        resp = self.client.get("/dashboard")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Ananya Verma", resp.data)
        self.assertIn(b"Overview", resp.data)
        self.assertIn(b"Profile Completion", resp.data)

    def test_dashboard_my_application_form_renders(self):
        """My Application page embeds the 7-section form pre-populated."""
        resp = self.client.get("/dashboard/application")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"1. Personal Details", resp.data)
        self.assertIn(b"2. Contact Details", resp.data)
        self.assertIn(b"3. Address Details", resp.data)
        self.assertIn(b"4. Educational Qualification", resp.data)
        self.assertIn(b"5. Experience &amp; Skills", resp.data)
        self.assertIn(b"6. Document Uploads", resp.data)
        self.assertIn(b"7. Declaration &amp; Consent", resp.data)

    def test_submit_application_via_dashboard(self):
        """Candidate can submit their initial application through dashboard."""
        photo_bytes = io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 100)
        resume_bytes = io.BytesIO(b"%PDF-1.4\n" + b"\x00" * 200)

        data = {
            "full_name": "Ananya Verma",
            "dob": "1999-07-22",
            "gender": "Female",
            "email": "ananya@example.com",
            "mobile": "9988776655",
            "alternate_mobile": "",
            "address_line1": "Flat 101, Green Heights",
            "city": "Hyderabad",
            "state": "Telangana",
            "pin": "500001",
            "country": "India",
            "qualification": "Bachelor's Degree",
            "institution": "Osmania University",
            "passing_year": "2021",
            "candidate_type": "Fresher",
            "skills": "Python, Django, Flask, SQL",
            "consent": "1",
            "photo": (photo_bytes, "ananya.jpg"),
            "resume": (resume_bytes, "ananya.pdf")
        }

        resp = self.client.post("/dashboard/application", data=data, content_type="multipart/form-data", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Application submitted successfully", resp.data)

        # Check DB association with candidate_id
        with self.app.app_context():
            db = get_db()
            app = db.execute("SELECT * FROM applications WHERE candidate_id = ?", (self.cand_id,)).fetchone()
            self.assertIsNotNone(app)
            self.assertEqual(app["full_name"], "Ananya Verma")
            self.assertEqual(app["application_status"], "New")

    def test_edit_locking_when_under_review(self):
        """When an application is Under Review, editing is locked unless reopened."""
        photo_dir = self.app.config["PHOTO_FOLDER"]
        resume_dir = self.app.config["RESUME_FOLDER"]
        os.makedirs(photo_dir, exist_ok=True)
        os.makedirs(resume_dir, exist_ok=True)
        p_path = os.path.join(photo_dir, "ananya_p.jpg")
        r_path = os.path.join(resume_dir, "ananya_r.pdf")
        with open(p_path, "wb") as f:
            f.write(b"\xFF\xD8\xFF\xE0" + b"\x00" * 50)
        with open(r_path, "wb") as f:
            f.write(b"%PDF-1.4" + b"\x00" * 50)

        with self.app.app_context():
            db = get_db()
            db.execute("""
                INSERT INTO applications (
                    application_id, candidate_id, full_name, dob, age, gender, email,
                    mobile, address_line1, city, state, pin, country, qualification,
                    institution, passing_year, candidate_type, skills,
                    photo_original_name, photo_stored_name, photo_path, photo_mime_type, photo_size,
                    resume_original_name, resume_stored_name, resume_path, resume_mime_type, resume_size,
                    consent, application_status, reopened_for_editing
                ) VALUES (
                    'APP-2026-LOCKED1', ?, 'Ananya Verma', '1999-07-22', 26, 'Female', 'ananya@example.com',
                    '9988776655', 'Flat 101', 'Hyderabad', 'Telangana', '500001', 'India', 'Bachelor''s Degree',
                    'Osmania University', 2021, 'Fresher', 'Python',
                    'p.jpg', 'ananya_p.jpg', ?, 'image/jpeg', 100,
                    'r.pdf', 'ananya_r.pdf', ?, 'application/pdf', 100,
                    1, 'Under Review', 0
                )
            """, (self.cand_id, p_path, r_path))
            db.commit()

        # View application page: should show lock banner
        resp = self.client.get("/dashboard/application")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Application Editing Locked", resp.data)
        self.assertIn(b"disabled", resp.data)

        # Attempt to POST update should be rejected
        post_resp = self.client.post("/dashboard/application", data={"full_name": "Tampered Name"}, follow_redirects=True)
        self.assertIn(b"Editing is locked", post_resp.data)

    def test_edit_unlocked_when_admin_reopens(self):
        """When admin sets reopened_for_editing=1, candidate can edit."""
        photo_dir = self.app.config["PHOTO_FOLDER"]
        resume_dir = self.app.config["RESUME_FOLDER"]
        p_path = os.path.join(photo_dir, "ananya_p2.jpg")
        r_path = os.path.join(resume_dir, "ananya_r2.pdf")
        with open(p_path, "wb") as f:
            f.write(b"\xFF\xD8\xFF\xE0" + b"\x00" * 50)
        with open(r_path, "wb") as f:
            f.write(b"%PDF-1.4" + b"\x00" * 50)

        with self.app.app_context():
            db = get_db()
            db.execute("""
                INSERT INTO applications (
                    application_id, candidate_id, full_name, dob, age, gender, email,
                    mobile, address_line1, city, state, pin, country, qualification,
                    institution, passing_year, candidate_type, skills,
                    photo_original_name, photo_stored_name, photo_path, photo_mime_type, photo_size,
                    resume_original_name, resume_stored_name, resume_path, resume_mime_type, resume_size,
                    consent, application_status, reopened_for_editing
                ) VALUES (
                    'APP-2026-REOPEN1', ?, 'Ananya Verma', '1999-07-22', 26, 'Female', 'ananya@example.com',
                    '9988776655', 'Flat 101', 'Hyderabad', 'Telangana', '500001', 'India', 'Bachelor''s Degree',
                    'Osmania University', 2021, 'Fresher', 'Python',
                    'p.jpg', 'ananya_p2.jpg', ?, 'image/jpeg', 100,
                    'r.pdf', 'ananya_r2.pdf', ?, 'application/pdf', 100,
                    1, 'Under Review', 1
                )
            """, (self.cand_id, p_path, r_path))
            db.commit()

        resp = self.client.get("/dashboard/application")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Application Reopened by Administrator", resp.data)

    def test_update_profile_and_settings_removed(self):
        """Candidate can edit name/email, and Account Settings & Recent Activity are removed."""
        # Update profile
        prof_resp = self.client.post("/dashboard/profile", data={
            "full_name": "Ananya Sharma",
            "email": "ananya.sharma@example.com"
        }, follow_redirects=True)
        self.assertIn(b"Profile details updated successfully", prof_resp.data)

        # Verify Account Settings route is removed (returns 404)
        pw_resp = self.client.get("/dashboard/settings")
        self.assertEqual(pw_resp.status_code, 404)

        # Verify dashboard sidebar does NOT contain Account Settings
        dash_resp = self.client.get("/dashboard")
        self.assertNotIn(b"Account Settings", dash_resp.data)

        # Verify overview does NOT contain Recent Activity or registration timestamp message
        self.assertNotIn(b"Recent Activity", dash_resp.data)
        self.assertNotIn(b"Account registered on", dash_resp.data)

        with self.app.app_context():
            db = get_db()
            cand = db.execute("SELECT * FROM candidates WHERE id = ?", (self.cand_id,)).fetchone()
            self.assertEqual(cand["full_name"], "Ananya Sharma")

    def test_supabase_uri_completion_and_reopened_edit_without_reupload(self):
        """Candidates with supabase:// document URIs get 100% completion and can edit reopened apps without re-uploading."""
        from backend.routes.candidate_dashboard import calculate_profile_completion, has_existing_document

        with self.app.app_context():
            db = get_db()
            db.execute("""
                INSERT INTO applications (
                    application_id, candidate_id, full_name, dob, age, gender, email,
                    mobile, address_line1, city, state, pin, country, qualification,
                    institution, passing_year, candidate_type, skills,
                    photo_original_name, photo_stored_name, photo_path, photo_mime_type, photo_size,
                    resume_original_name, resume_stored_name, resume_path, resume_mime_type, resume_size,
                    consent, application_status, reopened_for_editing
                ) VALUES (
                    'APP-2026-SUPA01', ?, 'Ananya Verma', '1999-07-22', 26, 'Female', 'ananya@example.com',
                    '9988776655', 'Flat 101', 'Hyderabad', 'Telangana', '500001', 'India', 'Bachelor''s Degree',
                    'Osmania University', 2021, 'Fresher', 'Python, SQL',
                    'photo.jpg', 'photo_supa123.jpg', 'supabase://photos/photo_supa123.jpg', 'image/jpeg', 500,
                    'cv.pdf', 'resume_supa456.pdf', 'supabase://resumes/resume_supa456.pdf', 'application/pdf', 1200,
                    1, 'Under Review', 1
                )
            """, (self.cand_id,))
            db.commit()

            cand = db.execute("SELECT * FROM candidates WHERE id = ?", (self.cand_id,)).fetchone()
            app_row = db.execute("SELECT * FROM applications WHERE application_id = 'APP-2026-SUPA01'").fetchone()
            self.assertTrue(has_existing_document(app_row["photo_path"], app_row["photo_stored_name"]))
            self.assertTrue(has_existing_document(app_row["resume_path"], app_row["resume_stored_name"]))
            self.assertEqual(calculate_profile_completion(cand, app_row), 100)

        # Edit reopened application without uploading new photo or resume
        resp = self.client.post("/dashboard/application", data={
            "full_name": "Ananya Verma Updated",
            "dob": "1999-07-22",
            "gender": "Female",
            "email": "ananya@example.com",
            "mobile": "9988776655",
            "address_line1": "Flat 202, Updated Towers",
            "city": "Hyderabad",
            "state": "Telangana",
            "pin": "500001",
            "country": "India",
            "qualification": "Bachelor's Degree",
            "institution": "Osmania University",
            "passing_year": "2021",
            "candidate_type": "Fresher",
            "skills": "Python, SQL, Flask",
            "consent": "1"
        }, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"updated successfully", resp.data)

        with self.app.app_context():
            db = get_db()
            updated = db.execute("SELECT * FROM applications WHERE application_id = 'APP-2026-SUPA01'").fetchone()
            self.assertEqual(updated["full_name"], "Ananya Verma Updated")
            self.assertEqual(updated["photo_path"], "supabase://photos/photo_supa123.jpg")
            self.assertEqual(updated["resume_path"], "supabase://resumes/resume_supa456.pdf")
            self.assertEqual(updated["reopened_for_editing"], 0)

if __name__ == "__main__":
    unittest.main()
