import os
import re
import sqlite3
import threading
import time
from datetime import datetime, date
from flask import g, current_app
from werkzeug.security import generate_password_hash

# ----------------------------------------------------------------------
# Register explicit Python 3.12+ SQLite datetime adapters and converters
# Eliminates DeprecationWarning for default datetime adapters and converters
# ----------------------------------------------------------------------
def _adapt_datetime_iso(val):
    return val.isoformat(" ")

def _adapt_date_iso(val):
    return val.isoformat()

def _convert_timestamp_iso(val):
    try:
        s = val.decode("utf-8")
        return datetime.fromisoformat(s)
    except Exception:
        return s

def _convert_date_iso(val):
    try:
        s = val.decode("utf-8")
        return date.fromisoformat(s)
    except Exception:
        return s

sqlite3.register_adapter(datetime, _adapt_datetime_iso)
sqlite3.register_adapter(date, _adapt_date_iso)
sqlite3.register_converter("timestamp", _convert_timestamp_iso)
sqlite3.register_converter("date", _convert_date_iso)

# ======================================================================
# PostgreSQL Connection & Cursor Wrappers
# Seamlessly emulates SQLite cursor interface: translates '?' to '%s',
# sets cursor.lastrowid on INSERT, and returns dictionary-accessible rows.
# ======================================================================

class DbRow(dict):
    """
    Hybrid database row supporting both column-name lookup (row['col'], row.get('col'))
    AND positional integer indexing (row[0]), identical across SQLite and PostgreSQL.
    """
    __slots__ = ("_values",)

    def __init__(self, pairs, values):
        super().__init__(pairs)
        self._values = tuple(values)

    def __getitem__(self, key):
        if isinstance(key, (int, slice)):
            return self._values[key]
        return super().__getitem__(key)


def _sqlite_row_factory(cursor, row):
    """Build DbRow objects for SQLite queries so .get() and [0] both work."""
    cols = [col[0] for col in cursor.description]
    return DbRow(zip(cols, row), row)


def _open_sqlite_connection(db_path=None):
    """Open a configured SQLite connection with foreign keys and DbRow factory."""
    path = db_path or (current_app.config["DATABASE_PATH"] if current_app else "database/jobly.db")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = _sqlite_row_factory
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


class PostgresCursorWrapper:
    """Wraps psycopg2 cursor to provide uniform interface with SQLite cursor."""
    def __init__(self, raw_cursor):
        self._cur = raw_cursor
        self.lastrowid = None

    def execute(self, query, params=None):
        # Translate '?' parameter placeholders to '%s'
        pg_query = re.sub(r'(?<!\?)\?(?!\?)', '%s', query)
        exec_params = tuple(params) if params is not None and len(params) > 0 else None

        # Check if INSERT statement without explicit RETURNING
        stripped = pg_query.strip()
        is_insert = stripped.upper().startswith("INSERT INTO")
        has_returning = bool(re.search(r'\bRETURNING\b', stripped, re.IGNORECASE))

        if is_insert and not has_returning:
            # Append RETURNING id to capture lastrowid for PostgreSQL
            modified_query = stripped.rstrip(' ;\n\r') + ' RETURNING id'
            try:
                self._cur.execute("SAVEPOINT insert_ret_sp")
                self._cur.execute(modified_query, exec_params)
                row = self._cur.fetchone()
                if row:
                    self.lastrowid = row[0]
                self._cur.execute("RELEASE SAVEPOINT insert_ret_sp")
            except Exception:
                try:
                    self._cur.execute("ROLLBACK TO SAVEPOINT insert_ret_sp")
                except Exception:
                    pass
                self._cur.execute(pg_query, exec_params)
                self.lastrowid = None
        else:
            self._cur.execute(pg_query, exec_params)

        return self

    def _wrap_row(self, row):
        if row is None or not self._cur.description:
            return None
        cols = [desc[0] for desc in self._cur.description]
        return DbRow(zip(cols, row), row)

    def fetchone(self):
        return self._wrap_row(self._cur.fetchone())

    def fetchall(self):
        rows = self._cur.fetchall()
        if not rows or not self._cur.description:
            return []
        cols = [desc[0] for desc in self._cur.description]
        return [DbRow(zip(cols, r), r) for r in rows]

    def fetchmany(self, size=None):
        rows = self._cur.fetchmany(size) if size else self._cur.fetchmany()
        if not rows or not self._cur.description:
            return []
        cols = [desc[0] for desc in self._cur.description]
        return [DbRow(zip(cols, r), r) for r in rows]

    @property
    def rowcount(self):
        return self._cur.rowcount

    @property
    def description(self):
        return self._cur.description

    def close(self):
        return self._cur.close()

    def __iter__(self):
        if not self._cur.description:
            return
        cols = [desc[0] for desc in self._cur.description]
        for r in self._cur:
            yield DbRow(zip(cols, r), r)

_pg_pools = {}
_pg_pool_lock = threading.Lock()
_pg_conn_last_used = {}


def _get_pg_pool(url):
    """Get or create a thread-safe psycopg2 connection pool for the given DSN."""
    import psycopg2.pool
    with _pg_pool_lock:
        pool_obj = _pg_pools.get(url)
        if pool_obj is None or pool_obj.closed:
            pool_obj = psycopg2.pool.ThreadedConnectionPool(
                minconn=1,
                maxconn=5,
                dsn=url,
                connect_timeout=15,
                keepalives=1,
                keepalives_idle=30,
                keepalives_interval=10,
                keepalives_count=5,
            )
            _pg_pools[url] = pool_obj
        return pool_obj


def _acquire_pg_connection(url):
    """Acquire a verified live PostgreSQL connection from the pool."""
    pool_obj = _get_pg_pool(url)
    raw_conn = pool_obj.getconn()
    now_ts = time.monotonic()
    last_used = _pg_conn_last_used.get(id(raw_conn), 0.0)

    if bool(raw_conn.closed) or (now_ts - last_used > 25.0):
        healthy = False
        if not raw_conn.closed:
            try:
                raw_conn.rollback()
                with raw_conn.cursor() as ping_cur:
                    ping_cur.execute("SELECT 1")
                raw_conn.rollback()
                healthy = True
            except Exception:
                healthy = False
        if not healthy:
            try:
                pool_obj.putconn(raw_conn, close=True)
            except Exception:
                pass
            raw_conn = pool_obj.getconn()

    _pg_conn_last_used[id(raw_conn)] = now_ts
    return PostgresConnectionWrapper(raw_conn, pool_obj=pool_obj)


class PostgresConnectionWrapper:
    """Wraps psycopg2 connection to provide uniform interface with SQLite connection."""
    def __init__(self, raw_conn, pool_obj=None):
        self._conn = raw_conn
        self._pool = pool_obj
        self._released = False

    def cursor(self):
        cur = self._conn.cursor()
        return PostgresCursorWrapper(cur)

    def execute(self, query, params=None):
        cur = self.cursor()
        cur.execute(query, params)
        return cur

    def executescript(self, script):
        cur = self._conn.cursor()
        cur.execute(script)
        cur.close()

    def commit(self):
        return self._conn.commit()

    def rollback(self):
        return self._conn.rollback()

    def close(self):
        if self._released:
            return
        self._released = True
        if self._pool is not None:
            is_bad = bool(self._conn.closed)
            if not is_bad:
                try:
                    self._conn.rollback()
                    _pg_conn_last_used[id(self._conn)] = time.monotonic()
                except Exception:
                    is_bad = True
            try:
                self._pool.putconn(self._conn, close=is_bad)
            except Exception:
                pass
        else:
            return self._conn.close()


def is_postgres_configured():
    """Return True if DATABASE_URL points to a PostgreSQL database with valid credentials."""
    url = None
    if current_app:
        if "DATABASE_URL" in current_app.config:
            url = current_app.config.get("DATABASE_URL")
        else:
            url = os.environ.get("DATABASE_URL")
    else:
        url = os.environ.get("DATABASE_URL")

    if not url or not isinstance(url, str) or not url.startswith(("postgres://", "postgresql://")):
        return False

    placeholders = [
        "your_supabase",
        "[YOUR-PASSWORD]",
        "YOUR_DATABASE_PASSWORD",
        "YOUR_PASSWORD",
        "<PASSWORD>",
        "[PASSWORD]"
    ]
    for ph in placeholders:
        if ph in url:
            return False
    return True

def get_db(db_path=None):
    """
    Get a thread-local database connection.
    Connects to Supabase PostgreSQL when DATABASE_URL is configured.
    In production mode (APP_ENV=production), PostgreSQL is strictly required
    and any configuration or connection failure raises a RuntimeError.
    Falls back to local SQLite only when unconfigured in development/testing mode.
    """
    if "db" not in g:
        app_env = "development"
        if current_app:
            app_env = current_app.config.get("APP_ENV", os.environ.get("APP_ENV", "development")).lower()
        else:
            app_env = os.environ.get("APP_ENV", "development").lower()

        is_prod = (app_env == "production")

        if is_postgres_configured():
            import psycopg2
            url = None
            if current_app and "DATABASE_URL" in current_app.config:
                url = current_app.config.get("DATABASE_URL")
            if not url:
                url = os.environ.get("DATABASE_URL")

            if url and url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql://", 1)

            try:
                g.db = _acquire_pg_connection(url)
                g.db_type = "postgres"
            except Exception as e:
                if is_prod:
                    raise RuntimeError(
                        f"CRITICAL: Failed to connect to production PostgreSQL database: {type(e).__name__}. "
                        "Silent fallback to SQLite is strictly forbidden in production mode."
                    )
                else:
                    if current_app:
                        current_app.logger.warning(
                            f"PostgreSQL connection failed ({type(e).__name__}). Falling back to SQLite in development."
                        )
                    g.db = _open_sqlite_connection(db_path)
                    g.db_type = "sqlite"
        else:
            if is_prod:
                raise RuntimeError(
                    "CRITICAL: PostgreSQL is not configured in production mode. "
                    "Ensure valid DATABASE_URL is set in environment. Silent fallback to SQLite is prohibited in production."
                )
            g.db = _open_sqlite_connection(db_path)
            g.db_type = "sqlite"

    return g.db

def close_db(e=None):
    """Close the database connection at the end of the request."""
    db = g.pop("db", None)
    if db is not None:
        if e is not None:
            try:
                db.rollback()
            except Exception:
                pass
        try:
            db.close()
        except Exception:
            pass

def init_db(db_path=None):
    """
    Initialize database schema (PostgreSQL for Supabase or SQLite locally)
    and ensure default VAMSA administrator account is seeded.
    In production mode (APP_ENV=production), PostgreSQL is mandatory.
    """
    app_env = "development"
    if current_app:
        app_env = current_app.config.get("APP_ENV", os.environ.get("APP_ENV", "development")).lower()
    else:
        app_env = os.environ.get("APP_ENV", "development").lower()

    if app_env == "production" and not is_postgres_configured():
        raise RuntimeError(
            "CRITICAL: PostgreSQL is not configured in production mode during database initialization. "
            "Ensure valid DATABASE_URL is set in environment. Silent fallback to SQLite is prohibited in production."
        )

    if is_postgres_configured():
        init_postgres_db()
    else:
        init_sqlite_db(db_path)

def init_postgres_db():
    """Execute schema_postgres.sql against Supabase PostgreSQL and seed initial admin if empty."""
    import psycopg2
    url = None
    if current_app and "DATABASE_URL" in current_app.config:
        url = current_app.config.get("DATABASE_URL")
    if not url:
        url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("Cannot initialize PostgreSQL: DATABASE_URL is not set.")

    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    schema_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "schema_postgres.sql")

    conn = psycopg2.connect(url, connect_timeout=15)
    try:
        required_tables = {
            "admins",
            "candidates",
            "applications",
            "application_status_history",
            "password_reset_otps",
            "application_deletion_audit",
        }
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT tablename
                FROM pg_tables
                WHERE schemaname = 'public'
                  AND tablename = ANY(%s)
                """,
                (list(required_tables),),
            )
            existing_tables = {row[0] for row in cur.fetchall()}

        if existing_tables != required_tables:
            with open(schema_file, "r", encoding="utf-8") as f:
                schema_sql = f.read()
            with conn.cursor() as cur:
                cur.execute(schema_sql)
            conn.commit()

        # Seed initial admin ONLY if admins table has 0 rows and credentials exist
        default_user = (current_app.config.get("ADMIN_DEFAULT_USERNAME") if current_app 
                        else os.environ.get("ADMIN_DEFAULT_USERNAME"))
        default_pass = (current_app.config.get("ADMIN_DEFAULT_PASSWORD") if current_app 
                        else os.environ.get("ADMIN_DEFAULT_PASSWORD"))

        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM admins")
            admin_count = cur.fetchone()[0]
            if admin_count == 0 and default_user and default_pass:
                cur.execute(
                    "INSERT INTO admins (username, password_hash) VALUES (%s, %s)",
                    (default_user, generate_password_hash(default_pass))
                )
                conn.commit()
    finally:
        conn.close()

def init_sqlite_db(db_path=None):
    """Initialize local SQLite database schema and seed default admin if empty."""
    path = db_path or (current_app.config["DATABASE_PATH"] if current_app else "database/jobly.db")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON;")
    
    with conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            mobile TEXT UNIQUE NOT NULL,
            email TEXT DEFAULT '',
            password_hash TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id TEXT UNIQUE NOT NULL,
            candidate_id INTEGER REFERENCES candidates(id),
            full_name TEXT NOT NULL,
            dob TEXT NOT NULL,
            age INTEGER NOT NULL,
            gender TEXT NOT NULL,
            email TEXT NOT NULL,
            mobile TEXT NOT NULL,
            alternate_mobile TEXT,
            address_line1 TEXT NOT NULL,
            address_line2 TEXT,
            city TEXT NOT NULL,
            state TEXT NOT NULL,
            pin TEXT NOT NULL,
            country TEXT NOT NULL DEFAULT 'India',
            qualification TEXT NOT NULL,
            other_qualification TEXT,
            course TEXT,
            institution TEXT NOT NULL,
            passing_year INTEGER NOT NULL,
            percentage_cgpa TEXT,
            candidate_type TEXT NOT NULL,
            experience_years REAL DEFAULT 0,
            experience_months INTEGER DEFAULT 0,
            company_name TEXT,
            job_title TEXT,
            notice_period TEXT,
            skills TEXT NOT NULL,
            photo_original_name TEXT NOT NULL,
            photo_stored_name TEXT NOT NULL,
            photo_path TEXT NOT NULL,
            photo_mime_type TEXT NOT NULL,
            photo_size INTEGER NOT NULL,
            resume_original_name TEXT NOT NULL,
            resume_stored_name TEXT NOT NULL,
            resume_path TEXT NOT NULL,
            resume_mime_type TEXT NOT NULL,
            resume_size INTEGER NOT NULL,
            consent INTEGER NOT NULL DEFAULT 1,
            application_status TEXT NOT NULL DEFAULT 'New',
            admin_remarks TEXT DEFAULT '',
            reopened_for_editing INTEGER DEFAULT 0,
            submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS password_reset_otps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mobile TEXT NOT NULL,
            otp_hash TEXT NOT NULL,
            expires_at TIMESTAMP NOT NULL,
            attempts INTEGER DEFAULT 0,
            used INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS application_status_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
            previous_status TEXT NOT NULL,
            new_status TEXT NOT NULL,
            admin_id INTEGER,
            remarks TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS application_deletion_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id TEXT NOT NULL,
            admin_id INTEGER,
            admin_username TEXT,
            applicant_name TEXT,
            reason TEXT DEFAULT 'Permanent administrator deletion',
            deleted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_apps_code ON applications(application_id);
        CREATE INDEX IF NOT EXISTS idx_apps_status ON applications(application_status);
        CREATE INDEX IF NOT EXISTS idx_apps_email ON applications(email);
        CREATE INDEX IF NOT EXISTS idx_apps_mobile ON applications(mobile);
        CREATE INDEX IF NOT EXISTS idx_apps_submitted ON applications(submitted_at);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_candidates_mobile ON candidates(mobile);
        CREATE INDEX IF NOT EXISTS idx_otps_mobile ON password_reset_otps(mobile);
        CREATE INDEX IF NOT EXISTS idx_history_app_id ON application_status_history(application_id);
        CREATE INDEX IF NOT EXISTS idx_audit_app_id ON application_deletion_audit(application_id);
        CREATE INDEX IF NOT EXISTS idx_audit_deleted_at ON application_deletion_audit(deleted_at);
        """)

        # Migration: ensure candidate_id and reopened_for_editing exist in applications table
        cursor = conn.execute("PRAGMA table_info(applications)")
        existing_cols = [row[1] for row in cursor.fetchall()]
        if "candidate_id" not in existing_cols:
            conn.execute("ALTER TABLE applications ADD COLUMN candidate_id INTEGER REFERENCES candidates(id);")
        if "reopened_for_editing" not in existing_cols:
            conn.execute("ALTER TABLE applications ADD COLUMN reopened_for_editing INTEGER DEFAULT 0;")
        
        conn.execute("CREATE INDEX IF NOT EXISTS idx_apps_candidate_id ON applications(candidate_id);")

        # Seed initial admin ONLY if table is empty and credentials are provided
        admin_count = conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0]
        default_user = (current_app.config.get("ADMIN_DEFAULT_USERNAME") 
                        if current_app else os.environ.get("ADMIN_DEFAULT_USERNAME"))
        default_pass = (current_app.config.get("ADMIN_DEFAULT_PASSWORD") 
                        if current_app else os.environ.get("ADMIN_DEFAULT_PASSWORD"))

        if admin_count == 0 and default_user and default_pass:
            conn.execute(
                "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
                (default_user, generate_password_hash(default_pass))
            )
    conn.close()
