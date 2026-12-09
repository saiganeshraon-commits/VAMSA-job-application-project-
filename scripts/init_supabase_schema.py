"""
VAMSA Job Application Portal — Supabase PostgreSQL Schema Initializer
Creates the 6 application tables idempotently in Supabase PostgreSQL
and provisions the administrator account without migrating any SQLite records.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

# Load .env
load_dotenv(BASE_DIR / ".env")

def init_supabase():
    print("=" * 65)
    print("VAMSA PORTAL — SUPABASE POSTGRESQL SCHEMA INITIALIZATION")
    print("=" * 65)

    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url or "YOUR_DATABASE_PASSWORD" in database_url:
        print("[FAIL] Valid DATABASE_URL not found in .env.")
        return False

    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)

    schema_file = BASE_DIR / "schema_postgres.sql"
    if not schema_file.exists():
        print(f"[FAIL] Schema file not found at: {schema_file}")
        return False

    with open(schema_file, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    try:
        import psycopg2
        from werkzeug.security import generate_password_hash
    except ImportError as e:
        print(f"[FAIL] Missing dependency: {e}")
        return False

    try:
        conn = psycopg2.connect(database_url)
        print("[1/3] Connected to Supabase PostgreSQL.")

        # Execute schema
        print("[2/3] Applying schema (CREATE TABLE IF NOT EXISTS)...")
        with conn.cursor() as cur:
            cur.execute(schema_sql)
        conn.commit()
        print("      Schema applied successfully!")

        # Check admin table and provision initial admin if empty
        print("[3/3] Checking administrator account...")
        admin_user = os.environ.get("ADMIN_DEFAULT_USERNAME")
        admin_pass = os.environ.get("ADMIN_DEFAULT_PASSWORD")

        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM admins")
            admin_count = cur.fetchone()[0]

            if admin_count == 0:
                if admin_user and admin_pass:
                    hashed = generate_password_hash(admin_pass)
                    cur.execute(
                        "INSERT INTO admins (username, password_hash) VALUES (%s, %s)",
                        (admin_user, hashed)
                    )
                    conn.commit()
                    print(f"      Initial administrator '{admin_user}' provisioned.")
                else:
                    print("      [NOTICE] No admin credentials in environment. Skipping admin provisioning.")
            else:
                print(f"      {admin_count} administrator account(s) already exist. Passwords preserved unchanged.")

        # Inspect final tables
        print("\nVerifying Created Tables:")
        expected_tables = [
            "admins",
            "candidates",
            "applications",
            "application_status_history",
            "password_reset_otps",
            "application_deletion_audit"
        ]
        with conn.cursor() as cur:
            cur.execute("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
            """)
            existing_tables = {row[0] for row in cur.fetchall()}

            for t in expected_tables:
                status = "Created/Verified" if t in existing_tables else "FAILED"
                print(f"  - {t:<30}: {status}")

        conn.close()
        print("\n" + "=" * 65)
        print("[SUCCESS] Supabase PostgreSQL initialization complete!")
        print("Note: Zero SQLite records were transferred (clean database created).")
        print("=" * 65)
        return True

    except Exception as e:
        print(f"\n[FAIL] Schema initialization failed: {e}")
        return False

if __name__ == "__main__":
    init_supabase()
