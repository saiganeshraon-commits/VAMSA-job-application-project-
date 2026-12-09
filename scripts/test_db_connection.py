"""
VAMSA Job Application Portal — Database & Supabase Health Check Utility
Tests PostgreSQL connectivity, database availability, table status, and Supabase Storage without exposing credentials.
"""

import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

# Load environment variables from .env
dotenv_path = BASE_DIR / ".env"
if dotenv_path.exists():
    load_dotenv(dotenv_path)
    print(f"[OK] Loaded environment configuration from: {dotenv_path.name}")
else:
    print(f"[WARNING] No .env file found at {dotenv_path}. Using system environment variables.")

def mask_connection_url(url):
    """Safely mask password in PostgreSQL connection URL."""
    if not url:
        return "<NOT SET>"
    masked = re.sub(r':([^@/]+)@', ':******@', url)
    return masked

def mask_key(key):
    """Safely mask API key showing only first 6 and last 4 characters."""
    if not key or key.startswith("YOUR_"):
        return key or "<NOT SET>"
    if len(key) <= 12:
        return "******"
    return f"{key[:6]}...{key[-4:]}"

def test_database_connection():
    print("\n" + "=" * 65)
    print("VAMSA PORTAL — DATABASE & SUPABASE HEALTH CHECK")
    print("=" * 65)

    database_url = os.environ.get("DATABASE_URL", "").strip()
    supabase_url = os.environ.get("SUPABASE_URL", "").strip()
    supabase_pub = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()
    supabase_sec = os.environ.get("SUPABASE_SECRET_KEY", "").strip()

    print("\n1. Environment Configuration:")
    print(f"   DATABASE_URL:            {mask_connection_url(database_url)}")
    print(f"   SUPABASE_URL:            {supabase_url or '<NOT SET>'}")
    print(f"   SUPABASE_PUBLISHABLE_KEY:{mask_key(supabase_pub)}")
    print(f"   SUPABASE_SECRET_KEY:     {mask_key(supabase_sec)}")

    # Check for placeholder in DATABASE_URL
    placeholders = ["YOUR_DATABASE_PASSWORD", "[YOUR-PASSWORD]", "your_supabase", "<PASSWORD>"]
    has_placeholder = any(ph in database_url for ph in placeholders)

    if not database_url or has_placeholder:
        print("\n" + "!" * 65)
        print("ACTION REQUIRED: ENTER YOUR SUPABASE DATABASE PASSWORD")
        print("!" * 65)
        print("Your .env file contains a placeholder for the database password.")
        print("\nTo connect to your Supabase PostgreSQL database:")
        print("1. Open the file '.env' in your project root:")
        print(f"   Path: {dotenv_path}")
        print("2. Find the line starting with DATABASE_URL:")
        print("   DATABASE_URL=postgresql://postgres.mhbdtmangeursnbaclda:YOUR_DATABASE_PASSWORD@aws-1-ap-southeast-2.pooler.supabase.com:5432/postgres")
        print("3. Replace 'YOUR_DATABASE_PASSWORD' with your actual Supabase database password.")
        print("!" * 65 + "\n")
        return False

    # Fix URL scheme if needed
    clean_url = database_url
    if clean_url.startswith("postgres://"):
        clean_url = clean_url.replace("postgres://", "postgresql://", 1)

    print("\n2. Testing PostgreSQL Connectivity...")
    try:
        import psycopg2
    except ImportError:
        print("   [FAIL] 'psycopg2' is not installed. Please run: pip install psycopg2-binary")
        return False

    all_tables_present = False
    try:
        conn = psycopg2.connect(clean_url, connect_timeout=12)
        print("   [SUCCESS] Connected to PostgreSQL successfully!")
        
        with conn.cursor() as cur:
            cur.execute("SELECT version();")
            pg_version = cur.fetchone()[0]
            print(f"   PostgreSQL Version: {pg_version.split(',')[0]}")

            cur.execute("SELECT current_database(), current_user;")
            db_name, cur_user = cur.fetchone()
            print(f"   Database Name:      {db_name}")
            print(f"   Connected User:     {cur_user}")

            print("\n3. Inspecting Portal Tables in PostgreSQL...")
            expected_tables = [
                "admins",
                "candidates",
                "applications",
                "application_status_history",
                "password_reset_otps",
                "application_deletion_audit"
            ]

            cur.execute("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
            """)
            existing_tables = {row[0] for row in cur.fetchall()}

            missing_tables = [t for t in expected_tables if t not in existing_tables]
            
            print(f"   {'TABLE NAME':<30} | {'STATUS':<12} | {'RECORDS':<10}")
            print("   " + "-" * 56)
            for t in expected_tables:
                if t in existing_tables:
                    try:
                        cur.execute(f"SELECT COUNT(*) FROM {t}")
                        count = cur.fetchone()[0]
                        print(f"   {t:<30} | {'Present':<12} | {count:<10}")
                    except Exception:
                        print(f"   {t:<30} | {'Present':<12} | {'Error':<10}")
                else:
                    print(f"   {t:<30} | {'Missing':<12} | {'-':<10}")

            if missing_tables:
                print(f"\n   [NOTICE] {len(missing_tables)} expected table(s) missing: {', '.join(missing_tables)}")
                print("   Run schema initialization to create tables (no records will be migrated):")
                print("   python scripts/init_supabase_schema.py")
            else:
                all_tables_present = True
                print("\n   [ALL TABLES PRESENT] All 6 Supabase PostgreSQL tables are present.")

        conn.close()

    except psycopg2.OperationalError as e:
        err_str = str(e)
        print(f"\n   [FAIL] PostgreSQL Connection Failed:")
        print(f"   Error: {err_str.strip()}")
        
        print("\n   Troubleshooting Guidance:")
        if "password authentication failed" in err_str.lower():
            print("   -> Authentication Error: The password in DATABASE_URL was rejected by Supabase.")
            print("      1. Verify your database password in Supabase Dashboard.")
            print("      2. Ensure special characters like @, #, $, % are properly URL-encoded.")
        elif "could not translate host name" in err_str.lower():
            print("   -> Hostname Resolution Error: The host could not be resolved.")
            print("      Check internet connection and DNS settings.")
        elif "timeout" in err_str.lower():
            print("   -> Connection Timeout: The request took too long to reach Supabase.")
            print("      Verify that port 5432 is open and outbound traffic is permitted.")
        else:
            print("   -> Review connection string formatting in .env.")
        return False

    except Exception as e:
        print(f"\n   [FAIL] Unexpected error during connection: {e}")
        return False

    # 4. Test Supabase Storage & Buckets
    print("\n4. Testing Supabase Storage & Buckets...")
    if not supabase_sec or supabase_sec.startswith("YOUR_"):
        print("   [SKIP] SUPABASE_SECRET_KEY is not set or contains placeholder.")
        print("   Storage operations will gracefully fallback to local disk uploads.")
    else:
        try:
            from backend.supabase_storage import get_supabase_client
            client = get_supabase_client()
            if client:
                print("   [SUCCESS] Supabase client initialized.")
                try:
                    buckets = client.storage.list_buckets()
                    bucket_names = []
                    for b in buckets:
                        b_name = b.name if hasattr(b, 'name') else b.get('name') if isinstance(b, dict) else str(b)
                        bucket_names.append(b_name)
                    print(f"   Found Storage Buckets: {bucket_names}")
                    
                    for req_bucket in ["photos", "resumes"]:
                        if req_bucket in bucket_names:
                            print(f"   - Bucket '{req_bucket}': Present")
                        else:
                            print(f"   - Bucket '{req_bucket}': Missing (will be created automatically on first upload)")
                except Exception as b_err:
                    print(f"   [NOTICE] Could not list buckets: {b_err}")
            else:
                print("   [NOTICE] Supabase client could not be created.")
        except Exception as s_err:
            print(f"   [NOTICE] Storage test skipped: {s_err}")

    print("\n" + "=" * 65)
    summary_status = "PASS" if all_tables_present else "PASS (Tables pending initialization)"
    print(f"[SUMMARY] Health check completed: {summary_status}")
    print("=" * 65 + "\n")
    return True

if __name__ == "__main__":
    test_database_connection()
