import io
import os
import unittest
from datetime import datetime
from app import create_app
from config import TestConfig
from backend.database import init_db, get_db

class TestAdmin(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            init_db()
            db = get_db()
            # Clean slate
            db.execute("DELETE FROM applications")
            db.execute("DELETE FROM admins")
            db.commit()

            # Seed admin
            from werkzeug.security import generate_password_hash
            db.execute(
                "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
                ("vamsa", generate_password_hash("vamsa@1234"))
            )

            # Seed a sample application into SQLite
            now = datetime.now()
            
            # Create dummy files for documents
            photo_dir = self.app.config["PHOTO_FOLDER"]
            resume_dir = self.app.config["RESUME_FOLDER"]
            os.makedirs(photo_dir, exist_ok=True)
            os.makedirs(resume_dir, exist_ok=True)

            photo_path = os.path.join(photo_dir, "test_photo_sample.jpg")
            resume_path = os.path.join(resume_dir, "test_resume_sample.pdf")
            with open(photo_path, "wb") as f:
                f.write(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 100)
            with open(resume_path, "wb") as f:
                f.write(b"%PDF-1.4\n" + b"\x00" * 100)

            cursor = db.execute("""
                INSERT INTO applications (
                    application_id, full_name, dob, age, gender, email,
                    mobile, alternate_mobile, address_line1, address_line2,
                    city, state, pin, country, qualification, other_qualification,
                    course, institution, passing_year, percentage_cgpa,
                    candidate_type, experience_years, experience_months,
                    company_name, job_title, notice_period, skills,
                    photo_original_name, photo_stored_name, photo_path, photo_mime_type, photo_size,
                    resume_original_name, resume_stored_name, resume_path, resume_mime_type, resume_size,
                    consent, application_status, admin_remarks, submitted_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?
                )
            """, (
                "APP-2026-TEST01", "Vikram Singh", "1995-03-10", 31, "Male", "vikram.singh@example.com",
                "+91 98765 00001", "", "12 MG Road", "Suite 4B",
                "Pune", "Maharashtra", "411001", "India", "Bachelor's Degree", "",
                "B.E. Mechanical", "Pune University", 2017, "78%",
                "Experienced", 5.0, 0,
                "Tata Motors", "Senior Design Engineer", "1 Month", "CAD, Python, Mechanical Design, Project Management",
                "vikram.jpg", "test_photo_sample.jpg", photo_path, "image/jpeg", 1024,
                "vikram.pdf", "test_resume_sample.pdf", resume_path, "application/pdf", 2048,
                1, "New", "", now, now
            ))
            self.sample_app_id = cursor.lastrowid
            db.commit()

        # Login admin client
        self.client.post("/admin/login", data={
            "username": "vamsa",
            "password": "vamsa@1234"
        })

    def tearDown(self):
        with self.app.app_context():
            from backend.database import close_db
            close_db()

    def test_admin_dashboard_metrics(self):
        resp = self.client.get("/admin/dashboard")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Total Applications", resp.data)
        self.assertIn(b"Received Today", resp.data)
        self.assertIn(b"Fresher Candidates", resp.data)
        self.assertIn(b"Experienced Candidates", resp.data)
        self.assertIn(b"Vikram Singh", resp.data)
        self.assertIn(b"APP-2026-TEST01", resp.data)

    def test_applications_registry_and_filtering(self):
        # View all
        resp = self.client.get("/admin/applications")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Candidate Applications Registry", resp.data)
        self.assertIn(b"Vikram Singh", resp.data)

        # Search by name (case-insensitive)
        resp_q = self.client.get("/admin/applications?q=vikram")
        self.assertEqual(resp_q.status_code, 200)
        self.assertIn(b"Vikram Singh", resp_q.data)

        # Invalid page parameter should safely default to page 1
        resp_bad_page = self.client.get("/admin/applications?page=invalid")
        self.assertEqual(resp_bad_page.status_code, 200)
        self.assertIn(b"Vikram Singh", resp_bad_page.data)

        # Search by non-matching query
        resp_none = self.client.get("/admin/applications?q=NonExistentPersonXYZ")
        self.assertEqual(resp_none.status_code, 200)
        self.assertIn(b"No applications match your selected filters", resp_none.data)

    def test_application_details_view(self):
        resp = self.client.get(f"/admin/applications/{self.sample_app_id}")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Vikram Singh", resp.data)
        self.assertIn(b"Tata Motors", resp.data)
        self.assertIn(b"CAD", resp.data)
        self.assertIn(b"Python", resp.data)
        self.assertIn(b"Application Decision", resp.data)

    def test_status_update_and_remarks(self):
        resp = self.client.post(f"/admin/applications/{self.sample_app_id}/status", data={
            "status": "Shortlisted",
            "remarks": "Solid candidate for automotive design team."
        }, follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Application status updated", resp.data)

        # Check DB
        with self.app.app_context():
            db = get_db()
            rec = db.execute("SELECT application_status, admin_remarks FROM applications WHERE id = ?", (self.sample_app_id,)).fetchone()
            self.assertEqual(rec["application_status"], "Shortlisted")
            self.assertEqual(rec["admin_remarks"], "Solid candidate for automotive design team.")

    def test_print_dossier(self):
        resp = self.client.get(f"/admin/applications/{self.sample_app_id}/print")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Candidate Application Dossier", resp.data)
        self.assertIn(b"Vikram Singh", resp.data)

    def test_csv_export(self):
        resp = self.client.get("/admin/export/csv")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("Content-Type"), "text/csv; charset=utf-8")
        self.assertIn(b"Application ID,Full Name,DOB", resp.data)
        self.assertIn(b"APP-2026-TEST01", resp.data)
        self.assertIn(b"Vikram Singh", resp.data)

    def test_document_viewing_and_downloading(self):
        # Inline photo view
        resp_photo = self.client.get(f"/documents/photo/{self.sample_app_id}")
        self.assertEqual(resp_photo.status_code, 200)
        self.assertEqual(resp_photo.headers.get("Content-Type"), "image/jpeg")
        resp_photo.close()

        # Inline resume view
        resp_resume = self.client.get(f"/documents/resume/{self.sample_app_id}")
        self.assertEqual(resp_resume.status_code, 200)
        self.assertEqual(resp_resume.headers.get("Content-Type"), "application/pdf")
        resp_resume.close()

        # Download resume
        resp_dl = self.client.get(f"/documents/download/resume/{self.sample_app_id}")
        self.assertEqual(resp_dl.status_code, 200)
        self.assertIn("attachment", resp_dl.headers.get("Content-Disposition", ""))
        resp_dl.close()

    def test_document_access_control(self):
        # Logout admin
        self.client.get("/admin/logout")

        # Anonymous user should be rejected (403)
        resp = self.client.get(f"/documents/photo/{self.sample_app_id}")
        self.assertEqual(resp.status_code, 403)
        resp.close()

    def test_delete_application(self):
        resp = self.client.post(f"/admin/applications/{self.sample_app_id}/delete", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"permanently deleted", resp.data)

        # Verify DB application record is permanently removed
        with self.app.app_context():
            db = get_db()
            rec = db.execute("SELECT * FROM applications WHERE id = ?", (self.sample_app_id,)).fetchone()
            self.assertIsNone(rec)

            # Verify audit trail record is created and preserved
            audit = db.execute("SELECT * FROM application_deletion_audit WHERE application_id = ?", ("APP-2026-TEST01",)).fetchone()
            self.assertIsNotNone(audit)
            self.assertEqual(audit["applicant_name"], "Vikram Singh")
            self.assertEqual(audit["admin_username"], "vamsa")

    def test_csv_export_neutralizes_formula_injection(self):
        """Formula prefixes (=, +, -, @, tab, CR) in candidate data are escaped in CSV export."""
        with self.app.app_context():
            db = get_db()
            db.execute(
                "UPDATE applications SET full_name = ?, skills = ?, admin_remarks = ? WHERE id = ?",
                ('=CMD("calc")', "+1+1, @SUM(A1)", "-2+3", self.sample_app_id),
            )
            db.commit()

        resp = self.client.get("/admin/export/csv")
        self.assertEqual(resp.status_code, 200)
        csv_text = resp.get_data(as_text=True)
        self.assertIn("'=CMD(", csv_text)
        self.assertIn("'+1+1, @SUM(A1)", csv_text)
        self.assertIn("'-2+3", csv_text)

if __name__ == "__main__":
    unittest.main()
