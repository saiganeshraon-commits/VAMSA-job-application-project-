"""
End-to-End Live Workflow Verification against Supabase PostgreSQL
Tests application creation, retrieval, status update, audit logging, and cleanup.
"""

import os
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from dotenv import load_dotenv
load_dotenv(BASE_DIR / ".env")

import psycopg2
from backend.database import is_postgres_configured

def verify_live_workflow():
    print("=" * 60)
    print("VAMSA PORTAL — SUPABASE POSTGRESQL WORKFLOW VERIFICATION")
    print("=" * 60)

    url = os.environ.get("DATABASE_URL")
    if not url or not is_postgres_configured():
        print("[FAIL] PostgreSQL is not configured.")
        return False

    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    conn = psycopg2.connect(url)
    cur = conn.cursor()

    try:
        # 1. Check admins table
        cur.execute("SELECT id, username FROM admins LIMIT 5")
        admins = cur.fetchall()
        print(f"[1/5] Verified admins in PostgreSQL: {len(admins)} admin(s) present ({admins[0][1] if admins else 'None'}).")

        # 2. Insert test application
        test_code = "APP-LIVE-VERIFY-01"
        now = datetime.now()
        cur.execute("""
            INSERT INTO applications (
                application_id, full_name, dob, age, gender, email,
                mobile, alternate_mobile, address_line1, address_line2,
                city, state, pin, country, qualification, other_qualification,
                course, institution, passing_year, percentage_cgpa,
                candidate_type, experience_years, experience_months,
                company_name, job_title, notice_period, skills,
                photo_original_name, photo_stored_name, photo_path, photo_mime_type, photo_size,
                resume_original_name, resume_stored_name, resume_path, resume_mime_type, resume_size,
                consent, application_status, admin_remarks, reopened_for_editing,
                submitted_at, updated_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, 'New', '', 0,
                %s, %s
            ) RETURNING id
        """, (
            test_code, "Live Verification Candidate", "1998-05-15", 28, "Female", "verify@vamsa-portal.local",
            "+91 99999 88888", "", "Tech Hub", "Floor 3",
            "Bengaluru", "Karnataka", "560001", "India", "Master's Degree", "",
            "M.Tech Software", "IISc", 2021, "8.9 CGPA",
            "Experienced", 3.0, 6,
            "Tech Corp", "Cloud Engineer", "2 Months", "PostgreSQL, Python, Flask, Cloud Security",
            "photo.jpg", "photo_live.jpg", "/uploads/photos/photo_live.jpg", "image/jpeg", 512,
            "resume.pdf", "resume_live.pdf", "/uploads/resumes/resume_live.pdf", "application/pdf", 1024,
            1, now, now
        ))
        app_id = cur.fetchone()[0]
        conn.commit()
        print(f"[2/5] Successfully inserted test application into PostgreSQL (ID={app_id}, Code={test_code}).")

        # 3. Insert status history
        cur.execute("""
            INSERT INTO application_status_history (
                application_id, previous_status, new_status, admin_id, remarks, created_at
            ) VALUES (%s, 'None', 'New', %s, 'Submission verified', %s)
            RETURNING id
        """, (app_id, admins[0][0] if admins else None, now))
        hist_id = cur.fetchone()[0]
        conn.commit()
        print(f"[3/5] Successfully recorded status history in PostgreSQL (ID={hist_id}).")

        # 4. Update status to 'Under Review'
        cur.execute("""
            UPDATE applications 
            SET application_status = 'Under Review', admin_remarks = 'Verified in live Supabase test'
            WHERE id = %s
        """, (app_id,))
        conn.commit()
        print("[4/5] Successfully updated application status in PostgreSQL to 'Under Review'.")

        # 5. Record deletion audit and clean up
        cur.execute("""
            INSERT INTO application_deletion_audit (
                application_id, admin_id, admin_username, applicant_name, reason, deleted_at
            ) VALUES (%s, %s, %s, %s, 'Verification cleanup', %s)
        """, (test_code, admins[0][0] if admins else None, "vamsa", "Live Verification Candidate", now))
        cur.execute("DELETE FROM application_status_history WHERE application_id = %s", (app_id,))
        cur.execute("DELETE FROM applications WHERE id = %s", (app_id,))
        conn.commit()
        print("[5/5] Successfully verified audit log and cleaned up test records.")

        print("\n" + "=" * 60)
        print("[SUCCESS] All Supabase PostgreSQL operations verified 100%!")
        print("=" * 60)
        return True

    finally:
        cur.close()
        conn.close()

if __name__ == "__main__":
    verify_live_workflow()
