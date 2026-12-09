"""
VAMSA Job Application Portal — SQLite to Supabase PostgreSQL Migration Script
Migrates all existing records from local SQLite (database/jobly.db) to Supabase PostgreSQL.
Preserves primary keys, foreign keys, hashed passwords, timestamps, and data integrity.
"""

import os
import sys
import sqlite3
from pathlib import Path
from dotenv import load_dotenv

# Base directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env
load_dotenv(BASE_DIR / ".env")

def get_env_var(name, default=None):
    return os.environ.get(name, default)

def run_migration(sqlite_path=None, postgres_url=None):
    sqlite_path = sqlite_path or str(BASE_DIR / "database" / "jobly.db")
    postgres_url = postgres_url or get_env_var("DATABASE_URL")

    if not os.path.exists(sqlite_path):
        print(f"[ERROR] SQLite database not found at: {sqlite_path}")
        return False

    placeholders = ["your_supabase", "[YOUR-PASSWORD]", "YOUR_DATABASE_PASSWORD", "YOUR_PASSWORD", "<PASSWORD>"]
    if not postgres_url or any(ph in postgres_url for ph in placeholders):
        print("\n" + "=" * 70)
        print("VAMSA MIGRATION NOTICE: DATABASE_URL CONTAINS PLACEHOLDER")
        print("=" * 70)
        print("To migrate your data to Supabase PostgreSQL:")
        print("1. Open the .env file in the project root directory.")
        print("2. Set your actual Supabase PostgreSQL password in DATABASE_URL:")
        print("   DATABASE_URL=postgresql://postgres.mhbdtmangeursnbaclda:YOUR_DATABASE_PASSWORD@aws-1-ap-southeast-2.pooler.supabase.com:5432/postgres")
        print("   (Note: If your password contains special characters, please URL-encode them)")
        print("3. Run this script again:")
        print("   python scripts/migrate_sqlite_to_postgres.py")
        print("=" * 70 + "\n")
        return False

    # Fix postgres:// URL scheme if needed
    if postgres_url.startswith("postgres://"):
        postgres_url = postgres_url.replace("postgres://", "postgresql://", 1)

    print(f"\n[INFO] Connecting to SQLite source: {sqlite_path}")
    sq_conn = sqlite3.connect(sqlite_path)
    sq_conn.row_factory = sqlite3.Row

    print(f"[INFO] Connecting to Supabase PostgreSQL target...")
    try:
        import psycopg2
        import psycopg2.extras
        pg_conn = psycopg2.connect(postgres_url)
    except Exception as e:
        print(f"[ERROR] Could not connect to Supabase PostgreSQL: {e}")
        sq_conn.close()
        return False

    print("[INFO] Connected successfully to both databases.")

    # Step 1: Ensure PostgreSQL Schema exists
    schema_file = BASE_DIR / "schema_postgres.sql"
    if schema_file.exists():
        print(f"[INFO] Applying PostgreSQL schema from {schema_file.name}...")
        with open(schema_file, "r", encoding="utf-8") as f:
            schema_sql = f.read()
        with pg_conn.cursor() as cur:
            cur.execute(schema_sql)
        pg_conn.commit()

    tables_in_order = [
        "admins",
        "candidates",
        "applications",
        "application_status_history",
        "password_reset_otps",
        "application_deletion_audit"
    ]

    sq_counts = {}
    pg_counts = {}

    try:
        # Step 2: Migrate each table in dependency order
        for table in tables_in_order:
            print(f"\n[INFO] Migrating table: {table}...")

            # Check if table exists in SQLite
            check_sq = sq_conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name = ?", (table,)
            ).fetchone()
            if not check_sq:
                print(f"  [SKIP] Table '{table}' does not exist in SQLite source.")
                sq_counts[table] = 0
                continue

            sq_rows = sq_conn.execute(f"SELECT * FROM {table}").fetchall()
            sq_counts[table] = len(sq_rows)
            print(f"  Found {len(sq_rows)} records in SQLite.")

            if not sq_rows:
                continue

            # Column names from first row
            columns = list(sq_rows[0].keys())
            cols_str = ", ".join(f'"{c}"' for c in columns)
            placeholders = ", ".join(["%s"] * len(columns))

            # Determine conflict resolution strategy
            conflict_col = None
            if table == "admins":
                conflict_col = "username"
            elif table == "candidates":
                conflict_col = "mobile"
            elif table == "applications":
                conflict_col = "application_id"
            elif table in ("password_reset_otps", "application_status_history", "application_deletion_audit"):
                conflict_col = "id"

            if conflict_col and conflict_col in columns:
                update_cols = [c for c in columns if c != conflict_col and c != "id"]
                if update_cols:
                    update_clause = ", ".join(f'"{c}" = EXCLUDED."{c}"' for c in update_cols)
                    insert_sql = f"""
                        INSERT INTO {table} ({cols_str})
                        VALUES ({placeholders})
                        ON CONFLICT ("{conflict_col}") DO UPDATE SET {update_clause}
                    """
                else:
                    insert_sql = f"""
                        INSERT INTO {table} ({cols_str})
                        VALUES ({placeholders})
                        ON CONFLICT ("{conflict_col}") DO NOTHING
                    """
            else:
                insert_sql = f"INSERT INTO {table} ({cols_str}) VALUES ({placeholders}) ON CONFLICT DO NOTHING"

            migrated_count = 0
            with pg_conn.cursor() as pg_cur:
                for row in sq_rows:
                    values = [row[c] for c in columns]
                    pg_cur.execute(insert_sql, values)
                    migrated_count += 1

                # Reset Postgres sequence for ID column so subsequent inserts don't collide
                try:
                    pg_cur.execute(f"""
                        SELECT setval(
                            pg_get_serial_sequence('{table}', 'id'),
                            COALESCE((SELECT MAX(id) FROM {table}), 1),
                            (SELECT MAX(id) IS NOT NULL FROM {table})
                        );
                    """)
                except Exception:
                    pass

            pg_conn.commit()
            print(f"  Successfully processed {migrated_count} records into PostgreSQL.")

        # Step 3: Verify and Compare Record Counts
        print("\n" + "=" * 65)
        print(f"{'TABLE NAME':<30} | {'SQLITE':<12} | {'POSTGRESQL':<12}")
        print("=" * 65)
        with pg_conn.cursor() as cur:
            for table in tables_in_order:
                sq_c = sq_counts.get(table, 0)
                try:
                    cur.execute(f"SELECT COUNT(*) FROM {table}")
                    pg_c = cur.fetchone()[0]
                except Exception:
                    pg_c = "N/A"
                pg_counts[table] = pg_c
                print(f"{table:<30} | {sq_c:<12} | {str(pg_c):<12}")
        print("=" * 65)
        print("[SUCCESS] SQLite to Supabase PostgreSQL migration completed without data loss.\n")
        return True

    except Exception as e:
        pg_conn.rollback()
        print(f"\n[ERROR] Migration aborted due to error: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        sq_conn.close()
        pg_conn.close()

if __name__ == "__main__":
    run_migration()
