import io
import os
import unittest
from unittest.mock import MagicMock, patch
from flask import Flask
from werkzeug.datastructures import FileStorage
from app import create_app
from config import TestConfig
from backend.database import init_db, get_db
from backend.supabase_storage import (
    get_supabase_client,
    is_supabase_storage_enabled,
    validate_supabase_storage_config,
)
from backend.upload_handler import (
    remove_stored_file,
    save_uploaded_document,
    verify_file_signature,
)


class TestUploads(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            init_db()

    def tearDown(self):
        with self.app.app_context():
            from backend.database import close_db
            close_db()

    def test_magic_byte_verification(self):
        # Valid JPEG
        jpeg_stream = io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF\x00")
        self.assertTrue(verify_file_signature(jpeg_stream, "jpg"))

        # Valid PNG
        png_stream = io.BytesIO(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
        self.assertTrue(verify_file_signature(png_stream, "png"))

        # Valid PDF
        pdf_stream = io.BytesIO(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        self.assertTrue(verify_file_signature(pdf_stream, "pdf"))

        # Invalid fake PDF
        fake_pdf = io.BytesIO(b"NOT A REAL PDF FILE")
        self.assertFalse(verify_file_signature(fake_pdf, "pdf"))

    def test_reject_executable_upload(self):
        with self.app.app_context():
            bad_stream = io.BytesIO(b"MZ\x90\x00\x03\x00\x00\x00")
            file_storage = FileStorage(stream=bad_stream, filename="malware.exe")
            with self.assertRaises(ValueError) as ctx:
                save_uploaded_document(file_storage, "resume")
            self.assertIn("prohibited", str(ctx.exception).lower())

    def test_save_valid_photo(self):
        with self.app.app_context():
            photo_stream = io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 500)
            file_storage = FileStorage(stream=photo_stream, filename="my_photo.jpg")
            meta = save_uploaded_document(file_storage, "photo")
            self.assertEqual(meta["original_filename"], "my_photo.jpg")
            self.assertTrue(meta["stored_filename"].startswith("photo_"))
            self.assertEqual(meta["mime_type"], "image/jpeg")
            self.assertGreater(meta["file_size"], 0)
            self.assertTrue(os.path.exists(meta["storage_path"]))
            # Clean up created test file
            remove_stored_file(meta["storage_path"], doc_type="photo")

    def test_production_storage_config_requires_secret_or_service_role_key(self):
        """Production must refuse missing secret key or publishable/anon key fallback."""
        app = Flask(__name__)
        app.config.from_object(TestConfig)
        app.config["TESTING"] = False
        app.config["APP_ENV"] = "production"
        app.config["SUPABASE_URL"] = "https://example.supabase.co"
        app.config["SUPABASE_PUBLISHABLE_KEY"] = "sb_publishable_fake_key"
        app.config["SUPABASE_SECRET_KEY"] = None
        app.config["SUPABASE_SERVICE_ROLE_KEY"] = None

        with app.app_context():
            self.assertFalse(is_supabase_storage_enabled())
            with self.assertRaises(RuntimeError):
                validate_supabase_storage_config()
            with self.assertRaises(RuntimeError):
                get_supabase_client()

        # Publishable key placed inside SUPABASE_SECRET_KEY must also be rejected
        app.config["SUPABASE_SECRET_KEY"] = "sb_publishable_misplaced"
        with app.app_context():
            self.assertFalse(is_supabase_storage_enabled())
            with self.assertRaises(RuntimeError):
                validate_supabase_storage_config()

        # Valid SUPABASE_SERVICE_ROLE_KEY must pass startup validation
        app.config["SUPABASE_SECRET_KEY"] = None
        app.config["SUPABASE_SERVICE_ROLE_KEY"] = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.service_role"
        with app.app_context():
            self.assertTrue(validate_supabase_storage_config())
            self.assertTrue(is_supabase_storage_enabled())

    def test_production_startup_create_app_fails_without_storage_config(self):
        """create_app() in production mode must fail fast if Supabase Storage is not configured."""
        class MissingStorageProdConfig(TestConfig):
            TESTING = False
            APP_ENV = "production"
            SECRET_KEY = "prod_secret_key_for_test"
            DATABASE_URL = "postgresql://user:pass@localhost:5432/db"
            SUPABASE_URL = None
            SUPABASE_SECRET_KEY = None
            SUPABASE_SERVICE_ROLE_KEY = None

        with self.assertRaises(RuntimeError) as ctx:
            create_app(MissingStorageProdConfig)
        self.assertIn("SUPABASE_URL", str(ctx.exception))

    @patch("supabase.create_client")
    def test_supabase_direct_upload_canonical_uri_and_no_local_leftover(self, mock_create_client):
        """When Supabase Storage is configured, uploads store supabase:// URIs without leaving local files."""
        mock_client = MagicMock()
        mock_bucket = MagicMock()
        mock_client.storage.list_buckets.return_value = [{"name": "photos"}, {"name": "resumes"}]
        mock_client.storage.from_.return_value = mock_bucket
        mock_create_client.return_value = mock_client

        app = create_app(TestConfig)
        app.config["TESTING"] = False
        app.config["APP_ENV"] = "production"
        app.config["SUPABASE_URL"] = "https://unit-test-proj.supabase.co"
        app.config["SUPABASE_SECRET_KEY"] = "sb_secret_unit_test_key_12345"

        before_photos = set(os.listdir(app.config["PHOTO_FOLDER"]))

        with app.app_context():
            photo_stream = io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 300)
            file_storage = FileStorage(stream=photo_stream, filename="candidate_pic.jpg")
            meta = save_uploaded_document(file_storage, "photo")

            self.assertTrue(meta["storage_path"].startswith("supabase://photos/"))
            self.assertEqual(meta["storage_path"], f"supabase://photos/{meta['stored_filename']}")
            mock_client.storage.from_.assert_called_with("photos")
            mock_bucket.upload.assert_called_once()

            # Verify no local file was left behind in PHOTO_FOLDER
            after_photos = set(os.listdir(app.config["PHOTO_FOLDER"]))
            self.assertEqual(before_photos, after_photos)

            # Verify remove_stored_file preserves bucket/name from supabase:// URI
            remove_stored_file(meta["storage_path"], doc_type="photo")
            mock_bucket.remove.assert_called_once_with([meta["stored_filename"]])

    @patch("supabase.create_client")
    def test_production_upload_failure_no_local_fallback_and_cleanup(self, mock_create_client):
        """If Supabase upload fails in production, raise RuntimeError with no local fallback and clean up partial files."""
        mock_client = MagicMock()
        photo_bucket = MagicMock()
        resume_bucket = MagicMock()
        resume_bucket.upload.side_effect = Exception("Simulated Supabase S3 outage")

        def from_bucket(name):
            return photo_bucket if name == "photos" else resume_bucket

        mock_client.storage.list_buckets.return_value = [{"name": "photos"}, {"name": "resumes"}]
        mock_client.storage.from_.side_effect = from_bucket
        mock_create_client.return_value = mock_client

        app = create_app(TestConfig)
        app.config["TESTING"] = False
        app.config["APP_ENV"] = "production"
        app.config["SUPABASE_URL"] = "https://unit-test-fail.supabase.co"
        app.config["SUPABASE_SECRET_KEY"] = "sb_secret_unit_test_fail_123"
        app.config["WTF_CSRF_ENABLED"] = False

        before_resumes = set(os.listdir(app.config["RESUME_FOLDER"]))

        # 1. Direct upload failure raises RuntimeError and writes zero local files
        with app.app_context():
            resume_stream = io.BytesIO(b"%PDF-1.4\n" + b"\x00" * 200)
            fs = FileStorage(stream=resume_stream, filename="cv.pdf")
            with self.assertRaises(RuntimeError):
                save_uploaded_document(fs, "resume")
            self.assertEqual(before_resumes, set(os.listdir(app.config["RESUME_FOLDER"])))

        # 2. Full route rollback test: photo succeeds then resume fails -> photo is cleaned up from Supabase
        client = app.test_client()
        with client.session_transaction() as sess:
            sess["_csrf_token"] = "unit_test_csrf_token"

        resp = client.post(
            "/apply",
            data={
                "csrf_token": "unit_test_csrf_token",
                "full_name": "Neha Rao",
                "dob": "1999-01-10",
                "gender": "Female",
                "email": "neha.rao@example.com",
                "mobile": "9876543211",
                "address_line1": "101 Park View",
                "city": "Pune",
                "state": "Maharashtra",
                "pin": "411001",
                "country": "India",
                "qualification": "Bachelor's Degree",
                "institution": "Pune University",
                "passing_year": "2021",
                "candidate_type": "Fresher",
                "skills": "Python, SQL",
                "consent": "1",
                "photo": (io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 100), "neha.jpg"),
                "resume": (io.BytesIO(b"%PDF-1.4\n" + b"\x00" * 150), "neha_cv.pdf"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"failed", resp.data.lower())
        # Ensure photo uploaded during step 1 was removed from Supabase bucket during rollback
        photo_bucket.upload.assert_called_once()
        photo_bucket.remove.assert_called_once()

    @patch("supabase.create_client")
    def test_supabase_uri_persisted_in_db_and_rollback_on_db_error(self, mock_create_client):
        """End-to-end submission stores supabase:// URIs in DB, and DB failure cleans up both buckets."""
        mock_client = MagicMock()
        photo_bucket = MagicMock()
        resume_bucket = MagicMock()
        mock_client.storage.list_buckets.return_value = [{"name": "photos"}, {"name": "resumes"}]
        mock_client.storage.from_.side_effect = lambda name: photo_bucket if name == "photos" else resume_bucket
        mock_create_client.return_value = mock_client

        self.app.config["SUPABASE_URL"] = "https://unit-test-e2e.supabase.co"
        self.app.config["SUPABASE_SECRET_KEY"] = "sb_secret_unit_test_e2e_123"
        with self.app.app_context():
            db = get_db()
            db.execute("DELETE FROM applications")
            db.commit()

        before_photos = set(os.listdir(self.app.config["PHOTO_FOLDER"]))
        before_resumes = set(os.listdir(self.app.config["RESUME_FOLDER"]))

        resp = self.client.post(
            "/apply",
            data={
                "full_name": "Kiran Mehta",
                "dob": "1998-06-15",
                "gender": "Male",
                "email": "kiran.mehta@example.com",
                "mobile": "9876543212",
                "address_line1": "22 Marine Drive",
                "city": "Mumbai",
                "state": "Maharashtra",
                "pin": "400001",
                "country": "India",
                "qualification": "Bachelor's Degree",
                "institution": "Mumbai University",
                "passing_year": "2020",
                "candidate_type": "Fresher",
                "skills": "Python, Flask",
                "consent": "1",
                "photo": (io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 100), "kiran.jpg"),
                "resume": (io.BytesIO(b"%PDF-1.4\n" + b"\x00" * 150), "kiran.pdf"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Application Submitted Successfully", resp.data)

        # Verify canonical supabase:// URIs persisted in DB and no local files remain
        with self.app.app_context():
            db = get_db()
            rec = db.execute("SELECT photo_path, resume_path, photo_stored_name, resume_stored_name FROM applications WHERE email = 'kiran.mehta@example.com'").fetchone()
            self.assertIsNotNone(rec)
            self.assertEqual(rec["photo_path"], f"supabase://photos/{rec['photo_stored_name']}")
            self.assertEqual(rec["resume_path"], f"supabase://resumes/{rec['resume_stored_name']}")

        self.assertEqual(before_photos, set(os.listdir(self.app.config["PHOTO_FOLDER"])))
        self.assertEqual(before_resumes, set(os.listdir(self.app.config["RESUME_FOLDER"])))

        # Verify DB failure after upload removes both uploaded objects from Supabase Storage
        mock_db = MagicMock()
        mock_db.execute.side_effect = [None, Exception("Simulated DB insert failure")]
        with patch("backend.routes.applications.get_db", return_value=mock_db):
            resp_fail = self.client.post(
                "/apply",
                data={
                    "full_name": "Rollback Test",
                    "dob": "1998-06-15",
                    "gender": "Male",
                    "email": "rollback@example.com",
                    "mobile": "9876543213",
                    "address_line1": "22 Marine Drive",
                    "city": "Mumbai",
                    "state": "Maharashtra",
                    "pin": "400001",
                    "country": "India",
                    "qualification": "Bachelor's Degree",
                    "institution": "Mumbai University",
                    "passing_year": "2020",
                    "candidate_type": "Fresher",
                    "skills": "Python, Flask",
                    "consent": "1",
                    "photo": (io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 100), "rb.jpg"),
                    "resume": (io.BytesIO(b"%PDF-1.4\n" + b"\x00" * 150), "rb.pdf"),
                },
                content_type="multipart/form-data",
            )
        self.assertEqual(resp_fail.status_code, 200)
        self.assertIn(b"database error", resp_fail.data.lower())
        photo_bucket.remove.assert_called_once()
        resume_bucket.remove.assert_called_once()

    def test_unicode_filenames_telugu_and_hindi(self):
        """Telugu, Hindi, and other non-ASCII filenames must validate and preserve original metadata."""
        with self.app.app_context():
            for fname in ["రెజ్యూమ్.pdf", "मेरा_बायोडाटा.pdf"]:
                stream = io.BytesIO(b"%PDF-1.4\n" + b"\x00" * 150)
                fs = FileStorage(stream=stream, filename=fname)
                meta = save_uploaded_document(fs, "resume")
                self.assertEqual(meta["original_filename"], fname)
                self.assertTrue(meta["stored_filename"].startswith("resume_"))
                self.assertTrue(meta["stored_filename"].endswith(".pdf"))
                self.assertTrue(meta["stored_filename"].isascii())
                remove_stored_file(meta["storage_path"], doc_type="resume")

            # Empty stem after path cleanup gets safe fallback but preserves extension validation
            stream = io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 100)
            fs_dot = FileStorage(stream=stream, filename="../../.jpg")
            meta_dot = save_uploaded_document(fs_dot, "photo")
            self.assertEqual(meta_dot["original_filename"], "photo_document.jpg")
            remove_stored_file(meta_dot["storage_path"], doc_type="photo")

    def test_windows_path_parsing_and_explicit_bucket_deletion(self):
        """Windows backslash paths and custom folder names route to the exact explicit bucket without guessing."""
        from backend.supabase_storage import _extract_bucket_and_object

        bucket, obj = _extract_bucket_and_object(
            "resumes",
            r"D:\Job Application\uploads\photos_folder\resume_999.pdf",
            stored_name="resume_999.pdf",
        )
        self.assertEqual(bucket, "resumes")
        self.assertEqual(obj, "resume_999.pdf")

        b2, o2 = _extract_bucket_and_object("photos", "supabase://photos/photo_abc.jpg")
        self.assertEqual(b2, "photos")
        self.assertEqual(o2, "photo_abc.jpg")

        # Verify remove_stored_file targets resumes bucket even when path contains 'photo'
        with patch("supabase.create_client") as mock_cc:
            mock_client = MagicMock()
            mock_bucket = MagicMock()
            mock_client.storage.from_.return_value = mock_bucket
            mock_cc.return_value = mock_client

            self.app.config["SUPABASE_URL"] = "https://unit-test-winpath.supabase.co"
            self.app.config["SUPABASE_SECRET_KEY"] = "sb_secret_winpath_123"
            with self.app.app_context():
                remove_stored_file(
                    r"C:\users\photos_backup\resume_win123.pdf",
                    doc_type="resume",
                    stored_name="resume_win123.pdf",
                )
            mock_client.storage.from_.assert_called_once_with("resumes")
            mock_bucket.remove.assert_called_once_with(["resume_win123.pdf"])

    @patch("supabase.create_client")
    def test_signed_url_download_filename_nocache_headers_and_auth(self, mock_cc):
        """Signed redirects set attachment filename, no-cache headers, and enforce owner/admin access."""
        from werkzeug.security import generate_password_hash

        mock_client = MagicMock()
        mock_bucket = MagicMock()
        mock_bucket.create_signed_url.return_value = {"signedURL": "https://cdn.example.supabase.co/signed-token"}
        mock_client.storage.from_.return_value = mock_bucket
        mock_cc.return_value = mock_client

        self.app.config["SUPABASE_URL"] = "https://unit-test-dl.supabase.co"
        self.app.config["SUPABASE_SECRET_KEY"] = "sb_secret_dl_123"

        with self.app.app_context():
            db = get_db()
            db.execute("DELETE FROM applications")
            db.execute("DELETE FROM candidates")
            c1 = db.execute(
                "INSERT INTO candidates (full_name, mobile, password_hash) VALUES (?, ?, ?)",
                ("Owner", "9000000001", generate_password_hash("Pass123!")),
            ).lastrowid
            c2 = db.execute(
                "INSERT INTO candidates (full_name, mobile, password_hash) VALUES (?, ?, ?)",
                ("Other", "9000000002", generate_password_hash("Pass123!")),
            ).lastrowid
            app_id = db.execute("""
                INSERT INTO applications (
                    application_id, candidate_id, full_name, dob, age, gender, email,
                    mobile, address_line1, city, state, pin, country, qualification,
                    institution, passing_year, candidate_type, skills,
                    photo_original_name, photo_stored_name, photo_path, photo_mime_type, photo_size,
                    resume_original_name, resume_stored_name, resume_path, resume_mime_type, resume_size,
                    consent
                ) VALUES (
                    'APP-DL-01', ?, 'Owner', '1999-01-01', 27, 'Male', 'o@example.com',
                    '9000000001', 'Addr', 'City', 'State', '500001', 'India', 'Bachelor''s Degree',
                    'Univ', 2020, 'Fresher', 'Python',
                    'my_pic.jpg', 'photo_1.jpg', 'supabase://photos/photo_1.jpg', 'image/jpeg', 100,
                    'రెజ్యూమ్.pdf', 'resume_1.pdf', 'supabase://resumes/resume_1.pdf', 'application/pdf', 200, 1
                )
            """, (c1,)).lastrowid
            db.commit()

        # 1. Anonymous denied
        self.assertEqual(self.client.get(f"/documents/download/resume/{app_id}").status_code, 403)

        # 2. Other candidate denied
        with self.client.session_transaction() as sess:
            sess["is_candidate"] = True
            sess["candidate_id"] = c2
            sess["candidate_mobile"] = "9000000002"
        self.assertEqual(self.client.get(f"/documents/photo/{app_id}").status_code, 403)

        # 3. Owning candidate inline view -> inline signed URL + no-cache headers
        with self.client.session_transaction() as sess:
            sess["candidate_id"] = c1
            sess["candidate_mobile"] = "9000000001"
        r_view = self.client.get(f"/documents/resume/{app_id}")
        self.assertEqual(r_view.status_code, 302)
        self.assertIn("no-store", r_view.headers.get("Cache-Control", ""))
        self.assertEqual(r_view.headers.get("Pragma"), "no-cache")
        mock_bucket.create_signed_url.assert_called_with("resume_1.pdf", 600)

        # 4. Admin download -> passes original filename in options + no-cache headers
        with self.client.session_transaction() as sess:
            sess.clear()
            sess["is_admin"] = True
            sess["admin_id"] = 1
        r_dl = self.client.get(f"/documents/download/resume/{app_id}")
        self.assertEqual(r_dl.status_code, 302)
        self.assertIn("no-store", r_dl.headers.get("Cache-Control", ""))
        self.assertEqual(r_dl.headers.get("Pragma"), "no-cache")
        mock_bucket.create_signed_url.assert_called_with("resume_1.pdf", 600, options={"download": "రెజ్యూమ్.pdf"})

        # 5. Admin delete -> single remote deletion per bucket (no duplicates)
        mock_bucket.remove.reset_mock()
        r_del = self.client.post(f"/admin/applications/{app_id}/delete", follow_redirects=True)
        self.assertEqual(r_del.status_code, 200)
        self.assertEqual(mock_bucket.remove.call_count, 2)
        mock_bucket.remove.assert_any_call(["photo_1.jpg"])
        mock_bucket.remove.assert_any_call(["resume_1.pdf"])

    def test_proxyfix_forwarded_client_ip_and_https(self):
        """ProxyFix in production/Render trusts 1 proxy hop for client IP and HTTPS scheme."""
        class ProxyTestConfig(TestConfig):
            ENABLE_PROXY_FIX = True

        proxy_app = create_app(ProxyTestConfig)
        with proxy_app.test_client() as pc:
            @proxy_app.route("/_test_ip")
            def _test_ip():
                from flask import request
                return f"{request.remote_addr}|{request.scheme}"

            # Trust rightmost proxy entry; ignore spoofed left hops beyond 1 hop
            resp = pc.get(
                "/_test_ip",
                headers={
                    "X-Forwarded-For": "10.0.0.99, 203.0.113.45",
                    "X-Forwarded-Proto": "https",
                },
            )
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.data.decode(), "203.0.113.45|https")

    def test_capacity_limits_and_automatic_photo_compression(self):
        """Enforce 500 KB photo limit, 2 MB document-only resume rules, and 600x600 JPEG photo compression."""
        from PIL import Image

        with self.app.app_context():
            # 1. Verify configured limits and allowed resume formats (no image formats)
            self.assertEqual(self.app.config["MAX_PHOTO_SIZE"], 500 * 1024)
            self.assertEqual(self.app.config["MAX_RESUME_SIZE"], 2 * 1024 * 1024)
            self.assertEqual(self.app.config["ALLOWED_RESUME_EXTENSIONS"], {"pdf", "doc", "docx", "txt", "rtf"})

            # 2. Oversized >500 KB photo rejected with KB limit message
            big_photo = FileStorage(
                stream=io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * (501 * 1024)),
                filename="too_big.jpg",
            )
            with self.assertRaises(ValueError) as ctx_p:
                save_uploaded_document(big_photo, "photo")
            self.assertIn("500 KB", str(ctx_p.exception))

            # 3. Oversized >2 MB resume rejected with MB limit message
            big_resume = FileStorage(
                stream=io.BytesIO(b"%PDF-1.4\n" + b"\x00" * (2 * 1024 * 1024 + 10)),
                filename="too_big.pdf",
            )
            with self.assertRaises(ValueError) as ctx_r:
                save_uploaded_document(big_resume, "resume")
            self.assertIn("2 MB", str(ctx_r.exception))

            # 4. Image extension disallowed for resumes
            img_resume = FileStorage(
                stream=io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 100),
                filename="scan.jpg",
            )
            with self.assertRaises(ValueError) as ctx_ext:
                save_uploaded_document(img_resume, "resume")
            self.assertIn("Invalid file type", str(ctx_ext.exception))

            # 5. Real 1200x1200 PNG photo compresses to <= 600x600 optimized JPEG (~<= 60 KB)
            img = Image.new("RGBA", (1200, 900), (30, 90, 180, 255))
            png_buf = io.BytesIO()
            img.save(png_buf, format="PNG")
            png_buf.seek(0)
            fs_real = FileStorage(stream=png_buf, filename="portrait.png")
            meta = save_uploaded_document(fs_real, "photo")
            try:
                self.assertEqual(meta["mime_type"], "image/jpeg")
                self.assertTrue(meta["stored_filename"].endswith(".jpg"))
                self.assertLessEqual(meta["file_size"], 60 * 1024)
                with Image.open(meta["storage_path"]) as saved_img:
                    self.assertLessEqual(max(saved_img.size), 600)
                    self.assertEqual(saved_img.format, "JPEG")
            finally:
                remove_stored_file(meta["storage_path"], doc_type="photo")


if __name__ == "__main__":
    unittest.main()
