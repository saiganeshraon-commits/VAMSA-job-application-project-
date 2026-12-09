import io
import os
import unittest
from app import create_app
from config import TestConfig
from backend.database import init_db, get_db
from backend.validation import calculate_age, validate_phone

class TestApplications(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            init_db()
            db = get_db()
            db.execute("DELETE FROM applications")
            db.commit()

    def tearDown(self):
        with self.app.app_context():
            from backend.database import close_db
            close_db()

    def test_form_page_renders(self):
        resp = self.client.get("/apply")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Job Application Form", resp.data)
        self.assertIn(b"Personal Details", resp.data)
        self.assertIn(b"Contact Details", resp.data)
        self.assertIn(b"Address Details", resp.data)
        self.assertIn(b"Educational Qualification", resp.data)
        self.assertIn(b"Experience & Skills", resp.data)
        self.assertIn(b"Document Uploads", resp.data)
        self.assertIn(b"Declaration & Consent", resp.data)

    def test_age_calculation(self):
        # Calculate age from valid date of birth
        age_1998 = calculate_age("1998-05-15")
        self.assertGreaterEqual(age_1998, 27)

        # Invalid date format or text
        self.assertIsNone(calculate_age("not-a-date"))

        # Future date
        self.assertIsNone(calculate_age("2099-01-01"))

    def test_phone_validation(self):
        self.assertTrue(validate_phone("9876543210"))
        self.assertTrue(validate_phone("+91 98765 43210"))
        self.assertTrue(validate_phone("+91-9876543210"))
        self.assertFalse(validate_phone("123"))
        self.assertFalse(validate_phone("letters-not-allowed"))
        self.assertFalse(validate_phone(""))

    def test_full_application_submission_fresher(self):
        photo_bytes = io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 100)
        resume_bytes = io.BytesIO(b"%PDF-1.4\n" + b"\x00" * 200)

        data = {
            "full_name": "Aarav Sharma",
            "dob": "2002-04-12",
            "gender": "Male",
            "email": "aarav.sharma@example.com",
            "mobile": "+91 98765 43210",
            "alternate_mobile": "",
            "address_line1": "Flat 302, Sunrise Apartments",
            "address_line2": "Near Metro Station",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pin": "560001",
            "country": "India",
            "qualification": "Bachelor's Degree",
            "other_qualification": "",
            "course": "B.Tech Computer Science",
            "institution": "VTU Karnataka",
            "passing_year": "2024",
            "percentage_cgpa": "8.6 CGPA",
            "candidate_type": "Fresher",
            "skills": "Python, JavaScript, HTML, CSS, SQL",
            "consent": "1",
            "photo": (photo_bytes, "aarav_photo.jpg"),
            "resume": (resume_bytes, "aarav_resume.pdf")
        }

        resp = self.client.post("/apply", data=data, content_type="multipart/form-data", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Application Submitted Successfully", resp.data)
        self.assertIn(b"APP-", resp.data)
        self.assertIn(b"Aarav Sharma", resp.data)

        # Check database persistence
        with self.app.app_context():
            db = get_db()
            rec = db.execute("SELECT * FROM applications WHERE email = 'aarav.sharma@example.com'").fetchone()
            self.assertIsNotNone(rec)
            self.assertEqual(rec["candidate_type"], "Fresher")
            self.assertEqual(rec["experience_years"], 0.0)
            self.assertEqual(rec["application_status"], "New")
            self.assertEqual(rec["city"], "Bengaluru")
            self.assertTrue(os.path.exists(rec["photo_path"]))
            self.assertTrue(os.path.exists(rec["resume_path"]))

    def test_full_application_submission_experienced(self):
        photo_bytes = io.BytesIO(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00" * 100)
        resume_bytes = io.BytesIO(b"%PDF-1.4\n" + b"\x00" * 200)

        data = {
            "full_name": "Pooja Patel",
            "dob": "1994-08-20",
            "gender": "Female",
            "email": "pooja.patel@example.com",
            "mobile": "9876543210",
            "alternate_mobile": "9811122233",
            "address_line1": "402 Palm Heights, MG Road",
            "address_line2": "",
            "city": "Ahmedabad",
            "state": "Gujarat",
            "pin": "380001",
            "country": "India",
            "qualification": "Master's Degree",
            "other_qualification": "",
            "course": "M.Tech Software Engineering",
            "institution": "IIT Gandhinagar",
            "passing_year": "2018",
            "percentage_cgpa": "82%",
            "candidate_type": "Experienced",
            "experience_years": "5.5",
            "experience_months": "6",
            "company_name": "Tech Corp India",
            "job_title": "Lead Software Engineer",
            "notice_period": "1 Month",
            "skills": "Python, Flask, SQLite, React, Docker",
            "consent": "1",
            "photo": (photo_bytes, "pooja_photo.png"),
            "resume": (resume_bytes, "pooja_resume.pdf")
        }

        resp = self.client.post("/apply", data=data, content_type="multipart/form-data", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Application Submitted Successfully", resp.data)

        # Check database persistence
        with self.app.app_context():
            db = get_db()
            rec = db.execute("SELECT * FROM applications WHERE email = 'pooja.patel@example.com'").fetchone()
            self.assertIsNotNone(rec)
            self.assertEqual(rec["candidate_type"], "Experienced")
            self.assertEqual(rec["experience_years"], 5.5)
            self.assertEqual(rec["experience_months"], 6)
            self.assertEqual(rec["company_name"], "Tech Corp India")

    def test_validation_missing_photo_or_resume(self):
        data = {
            "full_name": "Incomplete Candidate",
            "dob": "2000-01-01",
            "gender": "Other",
            "email": "incomplete@example.com",
            "mobile": "9876543210",
            "address_line1": "Street 1",
            "city": "Delhi",
            "state": "Delhi",
            "pin": "110001",
            "country": "India",
            "qualification": "10th",
            "institution": "Delhi Public School",
            "passing_year": "2016",
            "candidate_type": "Fresher",
            "skills": "Communication",
            "consent": "1"
            # Missing photo and resume
        }
        resp = self.client.post("/apply", data=data, content_type="multipart/form-data")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Applicant photograph is mandatory", resp.data)
        self.assertIn(b"Applicant resume file is mandatory", resp.data)

    def test_honeypot_bot_rejection(self):
        data = {
            "full_name": "Spam Bot",
            "website": "http://spam-link.com",  # Honeypot trap filled
            "dob": "1995-01-01",
            "gender": "Male",
            "email": "bot@spam.com",
            "mobile": "9876543210",
            "consent": "1"
        }
        resp = self.client.post("/apply", data=data, content_type="multipart/form-data")
        self.assertIn(b"Spam bot submission detected", resp.data)

    def test_india_locations_dataset(self):
        """Bundled india_locations.json has 28 states, 8 UTs, and required cities."""
        import json
        loc_path = os.path.join(self.app.root_path, "static", "data", "india_locations.json")
        self.assertTrue(os.path.exists(loc_path))
        with open(loc_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(len(data), 36)
        self.assertIn("Karnataka", data)
        self.assertIn("Bengaluru", data["Karnataka"])
        self.assertIn("Mysuru", data["Karnataka"])
        self.assertIn("Mangaluru", data["Karnataka"])
        self.assertIn("Hubballi", data["Karnataka"])
        self.assertIn("Belagavi", data["Karnataka"])

        self.assertIn("Maharashtra", data)
        self.assertIn("Mumbai", data["Maharashtra"])
        self.assertIn("Pune", data["Maharashtra"])
        self.assertIn("Nagpur", data["Maharashtra"])
        self.assertIn("Nashik", data["Maharashtra"])

    def test_maharashtra_city_and_skills_submission(self):
        """Application submission with Maharashtra/Pune and comma-separated skills."""
        photo_bytes = io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 100)
        resume_bytes = io.BytesIO(b"%PDF-1.4\n" + b"\x00" * 200)

        data = {
            "full_name": "Sneha Kulkarni",
            "dob": "2000-03-15",
            "gender": "Female",
            "email": "sneha.kulkarni@example.com",
            "mobile": "9822334455",
            "address_line1": "FC Road, Shivajinagar",
            "city": "Pune",
            "state": "Maharashtra",
            "pin": "411004",
            "country": "India",
            "qualification": "Bachelor's Degree",
            "institution": "Pune University",
            "passing_year": "2022",
            "candidate_type": "Fresher",
            "skills": "Python, Django, PostgreSQL",
            "consent": "1",
            "photo": (photo_bytes, "sneha.jpg"),
            "resume": (resume_bytes, "sneha.pdf")
        }

        resp = self.client.post("/apply", data=data, content_type="multipart/form-data", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Application Submitted Successfully", resp.data)

        with self.app.app_context():
            db = get_db()
            rec = db.execute("SELECT * FROM applications WHERE email = 'sneha.kulkarni@example.com'").fetchone()
            self.assertIsNotNone(rec)
            self.assertEqual(rec["state"], "Maharashtra")
            self.assertEqual(rec["city"], "Pune")
            self.assertEqual(rec["skills"], "Python, Django, PostgreSQL")

    def test_other_city_manual_submission(self):
        """Application submission with manual other-city entry."""
        photo_bytes = io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 100)
        resume_bytes = io.BytesIO(b"%PDF-1.4\n" + b"\x00" * 200)

        data = {
            "full_name": "Vikram Patil",
            "dob": "1998-11-10",
            "gender": "Male",
            "email": "vikram.patil@example.com",
            "mobile": "9844556677",
            "address_line1": "Station Road",
            "city": "Dharwad",
            "state": "Karnataka",
            "pin": "580001",
            "country": "India",
            "qualification": "Bachelor's Degree",
            "institution": "Karnatak University",
            "passing_year": "2020",
            "candidate_type": "Fresher",
            "skills": "Java",
            "consent": "1",
            "photo": (photo_bytes, "vikram.jpg"),
            "resume": (resume_bytes, "vikram.pdf")
        }

        resp = self.client.post("/apply", data=data, content_type="multipart/form-data", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Application Submitted Successfully", resp.data)

        with self.app.app_context():
            db = get_db()
            rec = db.execute("SELECT * FROM applications WHERE email = 'vikram.patil@example.com'").fetchone()
            self.assertIsNotNone(rec)
            self.assertEqual(rec["city"], "Dharwad")
            self.assertEqual(rec["skills"], "Java")

    def test_vamsa_company_branding_across_pages(self):
        """VAMSA company branding is present on application form, auth, and admin screens."""
        # 1. Application form
        resp_apply = self.client.get("/apply")
        self.assertEqual(resp_apply.status_code, 200)
        self.assertIn(b"VAMSA", resp_apply.data)
        self.assertIn(b"Job Application Form", resp_apply.data)

        # 2. Candidate portal / registration
        resp_auth = self.client.get("/register")
        self.assertEqual(resp_auth.status_code, 200)
        self.assertIn(b"VAMSA", resp_auth.data)
        self.assertIn(b"VAMSA Candidate Portal", resp_auth.data)

        # 3. Admin login
        resp_admin = self.client.get("/admin/login")
        self.assertEqual(resp_admin.status_code, 200)
        self.assertIn(b"VAMSA", resp_admin.data)
        self.assertIn(b"VAMSA Recruiter Admin", resp_admin.data)

if __name__ == "__main__":
    unittest.main()
