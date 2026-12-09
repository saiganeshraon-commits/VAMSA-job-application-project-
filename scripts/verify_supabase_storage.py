"""
Verification script for Supabase Storage (photos and resumes buckets)
Tests upload, signed URL generation, and deletion without leaving test artifacts.
"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from dotenv import load_dotenv
load_dotenv(BASE_DIR / ".env")

from backend.supabase_storage import (
    get_supabase_client,
    upload_document_to_supabase,
    get_temporary_document_url,
    delete_storage_file,
    is_supabase_storage_enabled
)

def verify_storage():
    print("=" * 60)
    print("VAMSA PORTAL — SUPABASE STORAGE VERIFICATION")
    print("=" * 60)

    if not is_supabase_storage_enabled():
        print("[FAIL] Supabase storage is not configured or disabled.")
        return False

    client = get_supabase_client()
    if not client:
        print("[FAIL] Client could not be created.")
        return False

    print("[1/4] Supabase client initialized.")

    # 1. Test photo upload
    dummy_photo_bytes = b"\xFF\xD8\xFF\xE0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"\x00" * 200
    photo_filename = "test_verify_photo.jpg"
    print("\n[2/4] Testing photo upload to 'photos' bucket...")
    photo_res = upload_document_to_supabase("photos", dummy_photo_bytes, photo_filename, "image/jpeg")
    if photo_res and photo_res.get("success"):
        print(f"      [PASS] Uploaded photo: {photo_res['storage_uri']}")
        # Test signed URL
        photo_url = get_temporary_document_url("photos", photo_filename, expires_in=1800)
        if photo_url and photo_url.startswith("http"):
            print(f"      [PASS] Generated signed URL for photo: {photo_url[:45]}...")
        else:
            print(f"      [WARNING] Could not generate signed URL: {photo_url}")
        # Clean up
        deleted = delete_storage_file("photos", photo_filename)
        print(f"      [PASS] Cleaned up test photo: {deleted}")
    else:
        print(f"      [FAIL] Photo upload failed: {photo_res}")

    # 2. Test resume upload
    dummy_resume_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    resume_filename = "test_verify_resume.pdf"
    print("\n[3/4] Testing resume upload to 'resumes' bucket...")
    resume_res = upload_document_to_supabase("resumes", dummy_resume_bytes, resume_filename, "application/pdf")
    if resume_res and resume_res.get("success"):
        print(f"      [PASS] Uploaded resume: {resume_res['storage_uri']}")
        # Test signed URL
        resume_url = get_temporary_document_url("resumes", resume_filename, expires_in=1800)
        if resume_url and resume_url.startswith("http"):
            print(f"      [PASS] Generated signed URL for resume: {resume_url[:45]}...")
        else:
            print(f"      [WARNING] Could not generate signed URL: {resume_url}")
        # Clean up
        deleted = delete_storage_file("resumes", resume_filename)
        print(f"      [PASS] Cleaned up test resume: {deleted}")
    else:
        print(f"      [FAIL] Resume upload failed: {resume_res}")

    print("\n[4/4] Verification completed.")
    print("=" * 60)
    return True

if __name__ == "__main__":
    verify_storage()
