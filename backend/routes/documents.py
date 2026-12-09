import os
from pathlib import Path
from flask import (
    Blueprint, send_file, abort, current_app, redirect, make_response
)
from backend.database import get_db
from backend.auth import is_admin_logged_in, is_candidate_logged_in, get_current_candidate
from backend.supabase_storage import get_temporary_document_url, is_supabase_storage_enabled

documents_bp = Blueprint("documents", __name__, url_prefix="/documents")

SIGNED_URL_EXPIRY_SECONDS = 600  # 10 minutes


def _apply_no_cache_headers(response):
    """Prevent browsers and shared proxies from caching private documents or signed URLs."""
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


def verify_path_containment(file_path):
    """Ensure local file resides within configured upload folder."""
    try:
        resolved_file = Path(file_path).resolve()
        upload_root = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
        return upload_root in resolved_file.parents or resolved_file.parent == upload_root
    except Exception:
        return False


def check_document_access(app_row):
    """
    Ensure only authorized users can view or download applicant documents:
    - Logged-in administrators have full access to all candidate dossiers.
    - Logged-in candidates have access strictly to their own submitted documents.
    """
    if is_admin_logged_in():
        return True
    if is_candidate_logged_in():
        cand = get_current_candidate()
        if cand:
            if app_row.get("candidate_id") and app_row["candidate_id"] == cand["id"]:
                return True
            if app_row.get("mobile") and app_row["mobile"] == cand["mobile"]:
                return True
    return False


def _serve_document(bucket_type, storage_path, stored_name, orig_name, mime_type, as_attachment=False):
    """Serve document via private Supabase Storage signed URL or authorized local file."""
    if is_supabase_storage_enabled():
        signed_url = get_temporary_document_url(
            bucket_type,
            storage_path,
            expires_in=SIGNED_URL_EXPIRY_SECONDS,
            download_name=orig_name if as_attachment else None,
            stored_name=stored_name,
        )
        if signed_url:
            return _apply_no_cache_headers(redirect(signed_url))

    if not storage_path or (isinstance(storage_path, str) and storage_path.startswith("supabase://")):
        abort(404, description="Document not found in remote storage.")

    if not os.path.exists(storage_path) or not verify_path_containment(storage_path):
        abort(404, description="Document not found on server.")

    resp = make_response(send_file(
        storage_path,
        mimetype=mime_type,
        as_attachment=as_attachment,
        download_name=orig_name,
    ))
    return _apply_no_cache_headers(resp)


@documents_bp.route("/photo/<int:app_id>")
def view_photo(app_id):
    """Serve applicant photo for inline display in admin dashboard and candidate portal."""
    db = get_db()
    app = db.execute(
        "SELECT id, candidate_id, mobile, photo_path, photo_stored_name, photo_mime_type, photo_original_name FROM applications WHERE id = ?",
        (app_id,)
    ).fetchone()
    if not app:
        abort(404, description="Application not found.")

    if not check_document_access(app):
        abort(403, description="Access denied. You do not have permission to view this photograph.")

    return _serve_document(
        "photos",
        app["photo_path"],
        app.get("photo_stored_name"),
        app["photo_original_name"],
        app["photo_mime_type"],
        as_attachment=False,
    )


@documents_bp.route("/resume/<int:app_id>")
def view_resume(app_id):
    """Inline preview of resume (PDF or image)."""
    db = get_db()
    app = db.execute(
        "SELECT id, candidate_id, mobile, resume_path, resume_stored_name, resume_mime_type, resume_original_name FROM applications WHERE id = ?",
        (app_id,)
    ).fetchone()
    if not app:
        abort(404, description="Application not found.")

    if not check_document_access(app):
        abort(403, description="Access denied. You do not have permission to view this resume.")

    return _serve_document(
        "resumes",
        app["resume_path"],
        app.get("resume_stored_name"),
        app["resume_original_name"],
        app["resume_mime_type"],
        as_attachment=False,
    )


@documents_bp.route("/download/<doc_type>/<int:app_id>")
def download_document(doc_type, app_id):
    """Download original photograph or resume file with original filename."""
    db = get_db()
    app = db.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if not app:
        abort(404, description="Application not found.")

    if not check_document_access(app):
        abort(403, description="Access denied. You do not have permission to download this document.")

    if doc_type == "photo":
        storage_path = app["photo_path"]
        stored_name = app.get("photo_stored_name")
        orig_name = app["photo_original_name"]
        mime = app["photo_mime_type"]
        bucket_type = "photos"
    elif doc_type == "resume":
        storage_path = app["resume_path"]
        stored_name = app.get("resume_stored_name")
        orig_name = app["resume_original_name"]
        mime = app["resume_mime_type"]
        bucket_type = "resumes"
    else:
        abort(400, description="Invalid document type.")

    return _serve_document(
        bucket_type,
        storage_path,
        stored_name,
        orig_name,
        mime,
        as_attachment=True,
    )
