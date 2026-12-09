import io
import os
import re
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from flask import g
from config import TestConfig
from app import app as wsgi_app, create_app
from backend.database import (
    _get_pg_pool, _pg_pools, _open_sqlite_connection, init_postgres_db, init_sqlite_db
)
from backend.supabase_storage import validate_supabase_storage_config


# Minimal valid binary payloads matching magic-byte validators
VALID_JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"\x00" * 64 + b"\xff\xd9"
VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"


def _make_isolated_prod_config(temp_dir):
    class IsolatedProdTestConfig(TestConfig):
        TESTING = True
        APP_ENV = "production"
        SECRET_KEY = "vamsa_unit_test_production_secret_key_32_bytes"
        DATABASE_URL = None
        DATABASE_PATH = os.path.join(temp_dir, "test_portal.db")
        PHOTO_FOLDER = os.path.join(temp_dir, "photos")
        RESUME_FOLDER = os.path.join(temp_dir, "resumes")
        SUPABASE_URL = "https://example.supabase.co"
        SUPABASE_SECRET_KEY = "sb_secret_unit_test_secret_key"
        SUPABASE_PUBLISHABLE_KEY = ""
        SUPABASE_PHOTO_BUCKET = "photos"
        SUPABASE_RESUME_BUCKET = "resumes"
        ADMIN_DEFAULT_USERNAME = "test_admin"
        ADMIN_DEFAULT_PASSWORD = "TestAdminPassword!2026"
        ENABLE_PROXY_FIX = True
        SKIP_DB_INIT_ON_STARTUP = True

    return IsolatedProdTestConfig


def _create_isolated_prod_app_with_sqlite(temp_dir):
    """Create a production-configured Flask app wired to an isolated temp SQLite test DB."""
    app = create_app(_make_isolated_prod_config(temp_dir))
    with app.app_context():
        init_sqlite_db(app.config["DATABASE_PATH"])

    @app.before_request
    def _bind_isolated_sqlite_db():
        if "db" not in g:
            g.db = _open_sqlite_connection(app.config["DATABASE_PATH"])
            g.db_type = "sqlite"

    return app


class TestProductionStartupValidation(unittest.TestCase):
    """Verify strict fail-fast startup guards when APP_ENV=production."""

    def test_rejects_missing_or_default_secret_key_in_production(self):
        temp_dir = tempfile.mkdtemp()
        try:
            for bad_secret in ("", "vamsa_dev_secret_key_change_in_production", "short_key"):
                class BadSecretConfig(TestConfig):
                    TESTING = False
                    APP_ENV = "production"
                    SECRET_KEY = bad_secret
                    DATABASE_URL = "postgresql://user:pass@localhost:5432/postgres"
                    SUPABASE_URL = "https://example.supabase.co"
                    SUPABASE_SECRET_KEY = "sb_secret_valid"
                    PHOTO_FOLDER = os.path.join(temp_dir, "photos")
                    RESUME_FOLDER = os.path.join(temp_dir, "resumes")

                with self.assertRaises(RuntimeError):
                    create_app(BadSecretConfig)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_rejects_missing_supabase_secret_key_in_production(self):
        temp_dir = tempfile.mkdtemp()
        try:
            class MissingStorageKeyConfig(TestConfig):
                TESTING = False
                APP_ENV = "production"
                SECRET_KEY = "strong_random_secret_key_for_prod_checks_123"
                DATABASE_URL = "postgresql://user:pass@localhost:5432/postgres"
                SUPABASE_URL = "https://example.supabase.co"
                SUPABASE_SECRET_KEY = ""
                SUPABASE_SERVICE_ROLE_KEY = ""
                SUPABASE_PUBLISHABLE_KEY = "sb_publishable_only"
                PHOTO_FOLDER = os.path.join(temp_dir, "photos")
                RESUME_FOLDER = os.path.join(temp_dir, "resumes")

            with self.assertRaises(RuntimeError):
                create_app(MissingStorageKeyConfig)

            with patch.dict(
                os.environ,
                {
                    "APP_ENV": "production",
                    "SUPABASE_URL": "https://example.supabase.co",
                    "SUPABASE_SECRET_KEY": "",
                    "SUPABASE_SERVICE_ROLE_KEY": "",
                    "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_only",
                },
                clear=False,
            ):
                with self.assertRaises(RuntimeError):
                    validate_supabase_storage_config()
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_enforces_secure_cookies_and_allows_valid_production_boot(self):
        temp_dir = tempfile.mkdtemp()
        try:
            class ValidProdConfig(TestConfig):
                TESTING = False
                APP_ENV = "production"
                SECRET_KEY = "strong_random_secret_key_for_prod_checks_123"
                DATABASE_URL = "postgresql://user:pass@localhost:5432/postgres"
                DATABASE_PATH = os.path.join(temp_dir, "never_used.db")
                SUPABASE_URL = "https://example.supabase.co"
                SUPABASE_SECRET_KEY = "sb_secret_unit_test_key"
                PHOTO_FOLDER = os.path.join(temp_dir, "photos")
                RESUME_FOLDER = os.path.join(temp_dir, "resumes")
                SESSION_COOKIE_SECURE = False  # Even if subclass sets False, startup enforces True

            with patch("app.init_db") as mock_init_db:
                app = create_app(ValidProdConfig)
                mock_init_db.assert_called_once()
                self.assertTrue(app.config["SESSION_COOKIE_SECURE"])
                self.assertTrue(app.config["SESSION_COOKIE_HTTPONLY"])
                self.assertEqual(app.config["SESSION_COOKIE_SAMESITE"], "Lax")
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_production_rejects_sqlite_fallback_during_init_db(self):
        from backend.database import init_db

        temp_dir = tempfile.mkdtemp()
        try:
            class MissingDbUrlConfig(_make_isolated_prod_config(temp_dir)):
                SKIP_DB_INIT_ON_STARTUP = True

            app = create_app(MissingDbUrlConfig)
            with app.app_context():
                with patch.dict(os.environ, {"APP_ENV": "production", "DATABASE_URL": ""}, clear=False):
                    app.config["DATABASE_URL"] = None
                    with self.assertRaises(RuntimeError):
                        init_db()
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


class TestPostgresPoolAndFastInit(unittest.TestCase):
    """Verify connection pool sizing and fast idempotent schema verification."""

    def test_pg_pool_configured_for_render_threads(self):
        fake_dsn = "postgresql://testuser:testpass@127.0.0.1:59999/testdb"
        with patch("psycopg2.pool.ThreadedConnectionPool") as mock_pool_cls:
            mock_pool = MagicMock()
            mock_pool.closed = False
            mock_pool_cls.return_value = mock_pool

            pool = _get_pg_pool(fake_dsn)
            self.assertIs(pool, mock_pool)
            mock_pool_cls.assert_called_once()
            _, kwargs = mock_pool_cls.call_args
            self.assertEqual(kwargs["minconn"], 1)
            self.assertEqual(kwargs["maxconn"], 5)
            self.assertEqual(kwargs["connect_timeout"], 15)
            _pg_pools.pop(fake_dsn, None)

    def test_init_postgres_skips_ddl_when_all_six_tables_exist(self):
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cur
        # First query: pg_tables returns all 6 required tables; second query: admins count = 1
        mock_cur.fetchall.return_value = [
            ("admins",),
            ("candidates",),
            ("applications",),
            ("application_status_history",),
            ("password_reset_otps",),
            ("application_deletion_audit",),
        ]
        mock_cur.fetchone.return_value = (1,)

        with patch("psycopg2.connect", return_value=mock_conn) as mock_connect:
            with patch.dict(
                os.environ,
                {"DATABASE_URL": "postgresql://user:pass@localhost:5432/postgres"},
                clear=False,
            ):
                init_postgres_db()

            mock_connect.assert_called_once_with(
                "postgresql://user:pass@localhost:5432/postgres",
                connect_timeout=15,
            )
            executed_sqls = [call.args[0] for call in mock_cur.execute.call_args_list]
            self.assertTrue(any("FROM pg_tables" in sql for sql in executed_sqls))
            self.assertTrue(any("SELECT COUNT(*) FROM admins" in sql for sql in executed_sqls))
            self.assertFalse(any("CREATE TABLE" in sql for sql in executed_sqls))

    def test_init_postgres_runs_ddl_when_table_missing(self):
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cur
        mock_cur.fetchall.return_value = [("admins",)]  # Missing 5 tables
        mock_cur.fetchone.return_value = (1,)

        with patch("psycopg2.connect", return_value=mock_conn):
            with patch.dict(
                os.environ,
                {"DATABASE_URL": "postgresql://user:pass@localhost:5432/postgres"},
                clear=False,
            ):
                init_postgres_db()

            executed_sqls = [call.args[0] for call in mock_cur.execute.call_args_list]
            self.assertTrue(any("CREATE TABLE" in sql for sql in executed_sqls))
            mock_conn.commit.assert_called()


class TestSecurityHeadersAndErrorMasking(unittest.TestCase):
    """Verify HTTP security headers, HSTS over HTTPS proxy, and production error masking."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.app = _create_isolated_prod_app_with_sqlite(self.temp_dir)
        self.client = self.app.test_client()

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _get_csrf_token(self, path="/"):
        resp = self.client.get(path)
        html = resp.get_data(as_text=True)
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
        self.assertIsNotNone(match, f"CSRF token input missing on {path}")
        return match.group(1)

    def test_security_headers_and_hsts_behind_https_proxy(self):
        resp_http = self.client.get("/")
        self.assertEqual(resp_http.status_code, 200)
        self.assertEqual(resp_http.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp_http.headers.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertEqual(resp_http.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertIn("Permissions-Policy", resp_http.headers)
        self.assertNotIn("Strict-Transport-Security", resp_http.headers)

        resp_https = self.client.get("/", headers={"X-Forwarded-Proto": "https"})
        self.assertEqual(resp_https.status_code, 200)
        self.assertIn("max-age=31536000", resp_https.headers.get("Strict-Transport-Security", ""))

    def test_production_masks_database_error_strings_on_apply_and_register(self):
        csrf = self._get_csrf_token()
        with patch("backend.routes.applications.save_uploaded_document") as mock_save:
            mock_save.side_effect = [
                {
                    "stored_filename": "photo.jpg",
                    "original_filename": "photo.jpg",
                    "storage_path": "supabase://photos/photo.jpg",
                },
                {
                    "stored_filename": "resume.pdf",
                    "original_filename": "resume.pdf",
                    "storage_path": "supabase://resumes/resume.pdf",
                },
            ]
            with patch("backend.routes.applications.remove_stored_file") as mock_rm:
                with patch("backend.routes.applications.generate_unique_app_id", side_effect=RuntimeError("SECRET_PG_DSN_LEAK")):
                    resp = self.client.post(
                        "/apply",
                        data={
                            "csrf_token": csrf,
                            "full_name": "Test Candidate",
                            "email": "test.candidate@example.com",
                            "mobile": "9876543210",
                            "dob": "1998-05-10",
                            "gender": "Male",
                            "address_line1": "Plot 12, Madhapur",
                            "state": "Telangana",
                            "city": "Hyderabad",
                            "pin": "500081",
                            "country": "India",
                            "qualification": "Bachelor's Degree",
                            "course": "Computer Science",
                            "institution": "JNTU Hyderabad",
                            "passing_year": "2020",
                            "percentage_cgpa": "8.4 CGPA",
                            "candidate_type": "Experienced",
                            "experience_years": "2",
                            "experience_months": "0",
                            "company_name": "Test Corp",
                            "job_title": "Software Engineer",
                            "notice_period": "Immediate",
                            "skills": "Python, Flask",
                            "consent": "1",
                            "photo": (io.BytesIO(VALID_JPEG_BYTES), "photo.jpg"),
                            "resume": (io.BytesIO(VALID_PDF_BYTES), "resume.pdf"),
                        },
                        content_type="multipart/form-data",
                    )
                    self.assertEqual(resp.status_code, 200)
                    body = resp.get_data(as_text=True)
                    self.assertNotIn("SECRET_PG_DSN_LEAK", body)
                    self.assertIn("Submission failed due to a temporary server error", body)
                    self.assertEqual(mock_rm.call_count, 2)

        # Register DB exception masking
        mock_db = MagicMock()
        first_cursor = MagicMock()
        first_cursor.fetchone.return_value = None
        mock_db.execute.side_effect = [first_cursor, RuntimeError("INTERNAL_SQL_STATE_42P01")]
        with patch("backend.routes.candidate_auth.get_db", return_value=mock_db):
            resp_reg = self.client.post(
                "/register",
                data={
                    "csrf_token": csrf,
                    "full_name": "Candidate Register",
                    "email": "reg@example.com",
                    "mobile": "9123456780",
                    "password": "StrongPass@123",
                    "confirm_password": "StrongPass@123",
                },
            )
            self.assertEqual(resp_reg.status_code, 200)
            reg_body = resp_reg.get_data(as_text=True)
            self.assertNotIn("INTERNAL_SQL_STATE_42P01", reg_body)
            self.assertIn("Registration failed due to a temporary server error", reg_body)


class TestRenderDeploymentArtifacts(unittest.TestCase):
    """Verify Procfile, render.yaml, WSGI entrypoint, and .gitignore hygiene."""

    def setUp(self):
        self.root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

    def test_wsgi_app_callable_and_procfile_configured(self):
        self.assertTrue(callable(wsgi_app))
        self.assertTrue(callable(wsgi_app.wsgi_app))

        procfile_path = os.path.join(self.root, "Procfile")
        self.assertTrue(os.path.isfile(procfile_path))
        with open(procfile_path, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("web:", content)
        self.assertIn("gunicorn", content)
        self.assertIn("--workers 1", content)
        self.assertIn("--threads 4", content)
        self.assertIn("--timeout 120", content)
        self.assertIn("0.0.0.0:$PORT", content)
        self.assertIn("app:app", content)

    def test_render_yaml_and_env_example_configured(self):
        render_path = os.path.join(self.root, "render.yaml")
        self.assertTrue(os.path.isfile(render_path))
        with open(render_path, "r", encoding="utf-8") as f:
            render_text = f.read()

        for expected in (
            "type: web",
            "runtime: python",
            "plan: free",
            "buildCommand: pip install -r requirements.txt",
            "startCommand: gunicorn --workers 1 --threads 4 --timeout 120 --bind 0.0.0.0:$PORT app:app",
            "healthCheckPath: /",
            "PYTHON_VERSION",
            "APP_ENV",
            "SECRET_KEY",
            "DATABASE_URL",
            "SUPABASE_URL",
            "SUPABASE_SECRET_KEY",
        ):
            self.assertIn(expected, render_text)

        env_example_path = os.path.join(self.root, ".env.example")
        with open(env_example_path, "r", encoding="utf-8") as f:
            env_example = f.read()
        self.assertIn("APP_ENV=", env_example)

        gitignore_path = os.path.join(self.root, ".gitignore")
        with open(gitignore_path, "r", encoding="utf-8") as f:
            gitignore = f.read()
        self.assertIn(".env", gitignore)
        self.assertIn("database/*.db", gitignore)


class TestEndToEndProductionWorkflow(unittest.TestCase):
    """Simulate full end-to-end production workflow with mocked private Supabase Storage."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.app = _create_isolated_prod_app_with_sqlite(self.temp_dir)
        self.client = self.app.test_client()
        self.bucket_store = {}

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _get_csrf_token(self, path="/register"):
        resp = self.client.get(path)
        html = resp.get_data(as_text=True)
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
        self.assertIsNotNone(match, f"CSRF token input missing on {path}")
        return match.group(1)

    def test_full_candidate_and_admin_lifecycle(self):
        def fake_upload(doc_type, file_bytes, unique_name, mime_type, raise_on_error=True):
            bucket = "photos" if doc_type == "photo" else "resumes"
            self.bucket_store[(bucket, unique_name)] = file_bytes
            return {
                "success": True,
                "bucket": bucket,
                "object_name": unique_name,
                "storage_uri": f"supabase://{bucket}/{unique_name}",
            }

        def fake_signed_url(bucket_type, stored_path, expires_in=600, download_name=None, stored_name=None):
            m = re.match(r"^supabase://([^/]+)/(.+)$", stored_path or "")
            if not m:
                return None
            bucket, obj = m.group(1), m.group(2)
            if (bucket, obj) not in self.bucket_store:
                return None
            dl_suffix = f"&download={download_name}" if download_name else ""
            return f"https://example.supabase.co/storage/v1/object/sign/{bucket}/{obj}?token=signed123{dl_suffix}"

        def fake_delete(bucket, stored_path, stored_name=None):
            m = re.match(r"^supabase://([^/]+)/(.+)$", stored_path or "")
            if not m:
                return False
            self.bucket_store.pop((m.group(1), m.group(2)), None)
            return True

        with patch("backend.upload_handler.upload_document_to_supabase", side_effect=fake_upload), \
             patch("backend.routes.documents.get_temporary_document_url", side_effect=fake_signed_url), \
             patch("backend.upload_handler.delete_storage_file", side_effect=fake_delete):

            # 1. Candidate registers
            csrf = self._get_csrf_token("/register")
            reg_resp = self.client.post(
                "/register",
                data={
                    "csrf_token": csrf,
                    "full_name": "Aarav Reddy",
                    "email": "aarav@example.com",
                    "mobile": "9888777666",
                    "password": "CandidatePass@2026",
                    "confirm_password": "CandidatePass@2026",
                },
                follow_redirects=False,
            )
            self.assertEqual(reg_resp.status_code, 302)
            self.assertIn("/dashboard/overview", reg_resp.headers["Location"])

            # 2. Candidate submits application with photo + PDF resume directly to Supabase Storage
            csrf = self._get_csrf_token("/dashboard/application")
            app_resp = self.client.post(
                "/dashboard/application",
                data={
                    "csrf_token": csrf,
                    "full_name": "Aarav Reddy",
                    "email": "aarav@example.com",
                    "mobile": "9888777666",
                    "dob": "1997-04-12",
                    "gender": "Male",
                    "address_line1": "Plot 42, Jubilee Hills",
                    "state": "Telangana",
                    "city": "Hyderabad",
                    "pin": "500033",
                    "country": "India",
                    "qualification": "Master's Degree",
                    "course": "Data Engineering",
                    "institution": "JNTU Hyderabad",
                    "passing_year": "2020",
                    "percentage_cgpa": "8.8 CGPA",
                    "candidate_type": "Experienced",
                    "experience_years": "4",
                    "experience_months": "0",
                    "company_name": "Vamsa Tech",
                    "job_title": "Data Engineer",
                    "notice_period": "1 Month",
                    "skills": "Python, PostgreSQL, Flask",
                    "consent": "1",
                    "photo": (io.BytesIO(VALID_JPEG_BYTES), "ఆరవ్_photo.jpg"),
                    "resume": (io.BytesIO(VALID_PDF_BYTES), "आराव_resume.pdf"),
                },
                content_type="multipart/form-data",
                follow_redirects=False,
            )
            self.assertEqual(app_resp.status_code, 302)

            # Verify ephemeral local disk stays completely empty
            self.assertEqual(os.listdir(self.app.config["PHOTO_FOLDER"]), [])
            self.assertEqual(os.listdir(self.app.config["RESUME_FOLDER"]), [])
            self.assertEqual(len(self.bucket_store), 2)

            # 3. Verify 100% completion and canonical URIs stored
            dash_resp = self.client.get("/dashboard/overview")
            self.assertEqual(dash_resp.status_code, 200)
            self.assertIn("100%", dash_resp.get_data(as_text=True))

            db = _open_sqlite_connection(self.app.config["DATABASE_PATH"])
            try:
                row = dict(db.execute("SELECT * FROM applications WHERE mobile = ?", ("9888777666",)).fetchone())
            finally:
                db.close()
            app_id = row["id"]
            self.assertTrue(row["photo_path"].startswith("supabase://photos/"))
            self.assertTrue(row["resume_path"].startswith("supabase://resumes/"))

            # 4. Candidate downloads own resume -> signed URL + no-store headers
            dl_resp = self.client.get(f"/documents/download/resume/{app_id}")
            self.assertEqual(dl_resp.status_code, 302)
            self.assertIn("https://example.supabase.co/storage/v1/object/sign/resumes/", dl_resp.headers["Location"])
            self.assertIn("no-store", dl_resp.headers.get("Cache-Control", ""))
            dl_resp.close()

            # 5. Another candidate cannot access private document (403)
            self.client.get("/logout")
            csrf = self._get_csrf_token("/register")
            self.client.post(
                "/register",
                data={
                    "csrf_token": csrf,
                    "full_name": "Other User",
                    "email": "other@example.com",
                    "mobile": "9777666555",
                    "password": "OtherPass@2026",
                    "confirm_password": "OtherPass@2026",
                },
            )
            forbidden_resp = self.client.get(f"/documents/resume/{app_id}")
            self.assertEqual(forbidden_resp.status_code, 403)
            forbidden_resp.close()

            # 6. Admin logs in, views details, reopens application, verifies candidate can update without re-upload, then deletes
            self.client.get("/logout")
            csrf = self._get_csrf_token("/admin/login")
            admin_login = self.client.post(
                "/admin/login",
                data={
                    "csrf_token": csrf,
                    "username": "test_admin",
                    "password": "TestAdminPassword!2026",
                },
                follow_redirects=False,
            )
            self.assertEqual(admin_login.status_code, 302)
            self.assertIn("/admin/dashboard", admin_login.headers["Location"])

            reopen_resp = self.client.post(
                f"/admin/applications/{app_id}/reopen",
                data={"csrf_token": csrf, "reopen_reason": "Update experience years"},
                follow_redirects=False,
            )
            self.assertEqual(reopen_resp.status_code, 302)

            # Log back in as first candidate and edit WITHOUT uploading files again
            self.client.get("/admin/logout")
            csrf = self._get_csrf_token("/")
            self.client.post(
                "/login",
                data={
                    "csrf_token": csrf,
                    "mobile": "9888777666",
                    "password": "CandidatePass@2026",
                },
            )
            csrf = self._get_csrf_token("/dashboard/application")
            edit_resp = self.client.post(
                "/dashboard/application",
                data={
                    "csrf_token": csrf,
                    "full_name": "Aarav Reddy",
                    "email": "aarav@example.com",
                    "mobile": "9888777666",
                    "dob": "1997-04-12",
                    "gender": "Male",
                    "address_line1": "Plot 42, Jubilee Hills",
                    "state": "Telangana",
                    "city": "Hyderabad",
                    "pin": "500033",
                    "country": "India",
                    "qualification": "Master's Degree",
                    "course": "Data Engineering",
                    "institution": "JNTU Hyderabad",
                    "passing_year": "2020",
                    "percentage_cgpa": "8.8 CGPA",
                    "candidate_type": "Experienced",
                    "experience_years": "5",
                    "experience_months": "0",
                    "company_name": "Vamsa Tech",
                    "job_title": "Lead Data Engineer",
                    "notice_period": "Immediate",
                    "skills": "Python, PostgreSQL, Flask, Render",
                    "consent": "1",
                },
                follow_redirects=False,
            )
            self.assertEqual(edit_resp.status_code, 302)
            self.assertEqual(len(self.bucket_store), 2)

            # Admin deletes application permanently -> both Supabase Storage objects removed
            self.client.get("/logout")
            csrf = self._get_csrf_token("/admin/login")
            self.client.post(
                "/admin/login",
                data={
                    "csrf_token": csrf,
                    "username": "test_admin",
                    "password": "TestAdminPassword!2026",
                },
            )
            del_resp = self.client.post(
                f"/admin/applications/{app_id}/delete",
                data={"csrf_token": csrf},
                follow_redirects=False,
            )
            self.assertEqual(del_resp.status_code, 302)
            self.assertEqual(self.bucket_store, {})

    def test_health_keepalive_and_loading_ui_rendered(self):
        """Health keep-alive endpoint returns 200 JSON, and UI pages render branded loader and new capacity copy."""
        h_get = self.client.get("/health")
        self.assertEqual(h_get.status_code, 200)
        self.assertEqual(h_get.get_json()["status"], "ok")
        self.assertIn("no-store", h_get.headers.get("Cache-Control", ""))

        h_head = self.client.head("/health")
        self.assertEqual(h_head.status_code, 200)

        for route in ("/", "/register", "/admin/login"):
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 200)
            html = resp.get_data(as_text=True)
            self.assertIn("vamsaLoaderOverlay", html)
            self.assertIn("<progress", html)
            self.assertIn("portal_ux.js", html)

        apply_html = self.client.get("/apply").get_data(as_text=True)
        self.assertIn("Max 500 KB", apply_html)
        self.assertIn("Supports PDF, DOC, DOCX, TXT, RTF (Max 2 MB)", apply_html)
        self.assertNotIn("Max 10 MB", apply_html)


if __name__ == "__main__":
    unittest.main()
