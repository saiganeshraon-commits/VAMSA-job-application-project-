"""
VAMSA Job Application Portal — File Storage Migration to Supabase Storage
Uploads all existing local resumes and photographs from local storage to Supabase Storage buckets.
"""

import os
import mimetypes
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

def migrate_files():
    supabase_url = os.environ.get("SUPABASE_URL")
    supabase_key = os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_KEY")

    placeholders = ["your_supabase", "YOUR_"]
    if not supabase_url or not supabase_key or any(ph in supabase_key for ph in placeholders):
        print("\n" + "=" * 70)
        print("VAMSA STORAGE NOTICE: SUPABASE_SECRET_KEY CONTAINS PLACEHOLDER")
        print("=" * 70)
        print("To migrate your files to Supabase Storage:")
        print("1. Open .env and set your regenerated SUPABASE_SECRET_KEY.")
        print("2. Run this script:")
        print("   python scripts/migrate_files_to_supabase.py")
        print("=" * 70 + "\n")
        return False

    from backend.supabase_storage import upload_document_to_supabase, ensure_bucket_exists, get_supabase_client
    client = get_supabase_client()
    if not client:
        print("[ERROR] Could not connect to Supabase Storage client.")
        return False

    photo_dir = BASE_DIR / "uploads" / "photos"
    resume_dir = BASE_DIR / "uploads" / "resumes"

    ensure_bucket_exists(client, "photos")
    ensure_bucket_exists(client, "resumes")

    print(f"\n[INFO] Starting document migration to Supabase Storage...")

    # Photos
    photo_count = 0
    if photo_dir.exists():
        for f in photo_dir.iterdir():
            if f.is_file() and not f.name.startswith("."):
                content_type, _ = mimetypes.guess_type(str(f))
                content_type = content_type or "image/jpeg"
                with open(f, "rb") as fp:
                    data = fp.read()
                res = upload_document_to_supabase("photos", data, f.name, content_type)
                if res and res.get("success"):
                    photo_count += 1
                    print(f"  Uploaded photo: {f.name}")
                else:
                    print(f"  [WARN] Failed uploading photo: {f.name}")

    # Resumes
    resume_count = 0
    if resume_dir.exists():
        for f in resume_dir.iterdir():
            if f.is_file() and not f.name.startswith("."):
                content_type, _ = mimetypes.guess_type(str(f))
                content_type = content_type or "application/pdf"
                with open(f, "rb") as fp:
                    data = fp.read()
                res = upload_document_to_supabase("resumes", data, f.name, content_type)
                if res and res.get("success"):
                    resume_count += 1
                    print(f"  Uploaded resume: {f.name}")
                else:
                    print(f"  [WARN] Failed uploading resume: {f.name}")

    print(f"\n[SUCCESS] Document migration complete.")
    print(f"  Total Photographs Uploaded: {photo_count}")
    print(f"  Total Resumes Uploaded:     {resume_count}\n")
    return True

if __name__ == "__main__":
    migrate_files()
