import os
import unittest
from flask import Flask
from config import Config, TestConfig, _resolve_secret_key
from backend.database import get_db, init_db, is_postgres_configured, close_db
from werkzeug.security import generate_password_hash, check_password_hash

class TestDatabaseSecurity(unittest.TestCase):
    def test_production_secret_key_guard(self):
        """In production, missing or blank SECRET_KEY must raise ValueError."""
        old_env = os.environ.get("APP_ENV")
        old_key = os.environ.get("SECRET_KEY")
        try:
            os.environ["APP_ENV"] = "production"
            os.environ["SECRET_KEY"] = ""
            with self.assertRaises(ValueError):
                _resolve_secret_key("production")
        finally:
            if old_env is not None:
                os.environ["APP_ENV"] = old_env
            else:
                os.environ.pop("APP_ENV", None)

            if old_key is not None:
                os.environ["SECRET_KEY"] = old_key
            else:
                os.environ.pop("SECRET_KEY", None)

    def test_production_no_silent_fallback_to_sqlite(self):
        """In production, get_db() must raise RuntimeError if PostgreSQL is not configured."""
        app = Flask(__name__)
        app.config["APP_ENV"] = "production"
        app.config["DATABASE_URL"] = None

        with app.app_context():
            with self.assertRaises(RuntimeError) as ctx:
                get_db()
            self.assertIn("Silent fallback to SQLite is prohibited", str(ctx.exception))

    def test_production_init_db_refuses_missing_database_url(self):
        """In production, init_db() must raise RuntimeError without creating or initializing SQLite."""
        test_sqlite_path = "database/test_should_never_exist.db"
        if os.path.exists(test_sqlite_path):
            try:
                os.remove(test_sqlite_path)
            except OSError:
                pass

        app = Flask(__name__)
        app.config["APP_ENV"] = "production"
        app.config["DATABASE_URL"] = None
        app.config["DATABASE_PATH"] = test_sqlite_path

        with app.app_context():
            with self.assertRaises(RuntimeError) as ctx:
                init_db()
            self.assertIn("Silent fallback to SQLite is prohibited", str(ctx.exception))
            # Verify SQLite database file was never created
            self.assertFalse(os.path.exists(test_sqlite_path))

    def test_admin_password_not_overwritten_on_restart(self):
        """Re-running init_db must never overwrite or reset an existing admin's password."""
        test_db_path = "database/test_admin_safety.db"
        if os.path.exists(test_db_path):
            try:
                os.remove(test_db_path)
            except OSError:
                pass

        app = Flask(__name__)
        app.config["APP_ENV"] = "testing"
        app.config["DATABASE_URL"] = None
        app.config["DATABASE_PATH"] = test_db_path
        app.config["ADMIN_DEFAULT_USERNAME"] = "vamsa"
        app.config["ADMIN_DEFAULT_PASSWORD"] = "initial_pass_123"

        try:
            with app.app_context():
                # 1. First initialization: seeds admin with initial_pass_123
                init_db()
                db = get_db()
                row = db.execute("SELECT password_hash FROM admins WHERE username = 'vamsa'").fetchone()
                self.assertIsNotNone(row)
                self.assertTrue(check_password_hash(row["password_hash"], "initial_pass_123"))

                # 2. Admin changes password to a new custom password
                new_custom_hash = generate_password_hash("AdminChangedPassword!999")
                db.execute("UPDATE admins SET password_hash = ? WHERE username = 'vamsa'", (new_custom_hash,))
                db.commit()

                # Close connection before re-init
                close_db()

                # 3. Simulate subsequent app restart / re-initialization with old or different default credentials
                app.config["ADMIN_DEFAULT_PASSWORD"] = "different_default_pass"
                init_db()

                # 4. Verify custom password was NOT overwritten
                db2 = get_db()
                row2 = db2.execute("SELECT password_hash FROM admins WHERE username = 'vamsa'").fetchone()
                self.assertTrue(check_password_hash(row2["password_hash"], "AdminChangedPassword!999"))
                self.assertFalse(check_password_hash(row2["password_hash"], "different_default_pass"))
                self.assertFalse(check_password_hash(row2["password_hash"], "initial_pass_123"))
                close_db()
        finally:
            if os.path.exists(test_db_path):
                try:
                    os.remove(test_db_path)
                except OSError:
                    pass

    def test_dbrow_and_postgres_wrapper_support_index_and_dict(self):
        """DbRow and PostgresCursorWrapper must support both row[0], row['col'], and row.get('col')."""
        from backend.database import DbRow, PostgresCursorWrapper

        row = DbRow(zip(["count", "status"], [42, "New"]), (42, "New"))
        self.assertEqual(row[0], 42)
        self.assertEqual(row[1], "New")
        self.assertEqual(row["count"], 42)
        self.assertEqual(row.get("status"), "New")
        self.assertIsNone(row.get("missing"))
        self.assertEqual(dict(row), {"count": 42, "status": "New"})

        class FakeRawCursor:
            description = [("count",), ("label",)]
            rowcount = 1
            def execute(self, q, p=None):
                pass
            def fetchone(self):
                return (7, "Active")
            def fetchall(self):
                return [(7, "Active"), (3, "Inactive")]
            def fetchmany(self, size=None):
                return [(7, "Active")]
            def __iter__(self):
                return iter([(7, "Active")])

        pg_cur = PostgresCursorWrapper(FakeRawCursor())
        one = pg_cur.fetchone()
        self.assertEqual(one[0], 7)
        self.assertEqual(one["count"], 7)
        self.assertEqual(one.get("label"), "Active")
        many = pg_cur.fetchall()
        self.assertEqual(many[1][0], 3)
        self.assertEqual(many[1]["label"], "Inactive")

if __name__ == "__main__":
    unittest.main()
