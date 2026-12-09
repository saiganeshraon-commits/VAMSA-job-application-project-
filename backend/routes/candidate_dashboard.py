import os
from datetime import datetime
from flask import (
    Blueprint, render_template, request, redirect, url_for,
    flash, session, abort, current_app
)
from werkzeug.security import check_password_hash, generate_password_hash
from backend.database import get_db
from backend.auth import candidate_required, get_current_candidate, logout_candidate
from backend.validation import (
    validate_application_form, validate_profile_update
)
from backend.upload_handler import save_uploaded_document, remove_stored_file
from backend.supabase_storage import is_supabase_storage_enabled
from backend.routes.applications import generate_unique_app_id

candidate_bp = Blueprint("candidate", __name__, url_prefix="/dashboard")

def get_candidate_application(candidate_id, mobile=None):
    """Retrieve existing application associated with candidate."""
    db = get_db()
    app = db.execute(
        "SELECT * FROM applications WHERE candidate_id = ? ORDER BY id DESC LIMIT 1",
        (candidate_id,)
    ).fetchone()
    if not app and mobile:
        app = db.execute(
            "SELECT * FROM applications WHERE mobile = ? ORDER BY id DESC LIMIT 1",
            (mobile,)
        ).fetchone()
        if app and not app["candidate_id"]:
            # Link candidate
            db.execute("UPDATE applications SET candidate_id = ? WHERE id = ?", (candidate_id, app["id"]))
            db.commit()
    return app

def has_existing_document(storage_path, stored_name=None):
    """
    Determine whether a document exists either in remote Supabase Storage
    (canonical 'supabase://' URI or stored_name when Supabase is enabled)
    or on the local filesystem during local development/testing.
    """
    if not storage_path and not stored_name:
        return False
    if isinstance(storage_path, str) and storage_path.startswith("supabase://"):
        return True
    if is_supabase_storage_enabled() and (stored_name or storage_path):
        return True
    if storage_path and os.path.exists(storage_path):
        return True
    return False


def calculate_profile_completion(candidate, application):
    """Calculate profile completion percentage (0 - 100%)."""
    if not candidate:
        return 0
    score = 25  # Base registration (Name, Mobile, Password)
    if candidate["email"]:
        score += 5
    if not application:
        return score

    # Check key application sections
    if application["dob"] and application["gender"]:
        score += 15
    if application["address_line1"] and application["city"] and application["state"] and application["pin"]:
        score += 15
    if application["qualification"] and application["institution"] and application["passing_year"]:
        score += 15
    if application["skills"]:
        score += 10
    if has_existing_document(application["photo_path"], application.get("photo_stored_name")):
        score += 7
    if has_existing_document(application["resume_path"], application.get("resume_stored_name")):
        score += 8

    return min(100, score)

def is_application_editable(application):
    """
    Returns (editable: bool, reason: str).
    Editable when:
    - No application exists yet
    - Status in ('Draft', 'New', 'Submitted')
    - Reopened for editing by admin (reopened_for_editing == 1)
    Locked when:
    - Status in ('Under Review', 'Shortlisted', 'Selected', 'Rejected') and reopened_for_editing == 0
    """
    if not application:
        return True, "Ready to start application."
    if application["reopened_for_editing"] == 1:
        return True, "Application has been unlocked by administrator for modifications."
    status = application["application_status"]
    if status in ("Draft", "New", "Submitted"):
        return True, "Editable"
    return False, f"Your application is currently '{status}'. Editing is locked while under recruitment review."


# ----------------- Dashboard Section 1: Overview -----------------

@candidate_bp.route("")
@candidate_bp.route("/")
@candidate_bp.route("/overview")
@candidate_required
def dashboard():
    """Candidate Dashboard Overview."""
    candidate = get_current_candidate()
    if not candidate:
        logout_candidate()
        return redirect(url_for("candidate_auth.register"))

    application = get_candidate_application(candidate["id"], candidate["mobile"])
    completion_pct = calculate_profile_completion(candidate, application)
    editable, edit_reason = is_application_editable(application)

    db = get_db()
    history = []
    if application:
        history = db.execute("""
            SELECT * FROM application_status_history
            WHERE application_id = ?
            ORDER BY created_at DESC
        """, (application["id"],)).fetchall()

    return render_template(
        "candidate/overview.html",
        active_page="overview",
        candidate=candidate,
        application=application,
        completion_pct=completion_pct,
        editable=editable,
        edit_reason=edit_reason,
        history=history
    )


# ----------------- Dashboard Section 2: My Application -----------------

@candidate_bp.route("/application", methods=["GET", "POST"])
@candidate_required
def my_application():
    """
    Candidate's complete 7-section Job Application Form embedded in dashboard.
    Pre-populates existing data and enforces edit locks.
    """
    candidate = get_current_candidate()
    if not candidate:
        logout_candidate()
        return redirect(url_for("candidate_auth.register"))
    application = get_candidate_application(candidate["id"], candidate["mobile"])
    editable, edit_reason = is_application_editable(application)

    if request.method == "POST":
        if not editable:
            flash("Editing is locked. You cannot modify your application while it is under review.", "danger")
            return redirect(url_for("candidate.my_application"))

        cleaned, errors = validate_application_form(request.form)

        # File validation: if application already has files, uploads are optional
        photo_file = request.files.get("photo")
        resume_file = request.files.get("resume")

        has_existing_photo = bool(
            application and has_existing_document(application["photo_path"], application.get("photo_stored_name"))
        )
        has_existing_resume = bool(
            application and has_existing_document(application["resume_path"], application.get("resume_stored_name"))
        )

        if not has_existing_photo and (not photo_file or not photo_file.filename):
            errors["photo"] = "Applicant photograph is mandatory."
        if not has_existing_resume and (not resume_file or not resume_file.filename):
            errors["resume"] = "Applicant resume file is mandatory."

        saved_files = []
        new_photo_meta = None
        new_resume_meta = None

        if not errors:
            try:
                if photo_file and photo_file.filename:
                    new_photo_meta = save_uploaded_document(photo_file, "photo")
                    saved_files.append((new_photo_meta["storage_path"], "photo", new_photo_meta["stored_filename"]))
                if resume_file and resume_file.filename:
                    new_resume_meta = save_uploaded_document(resume_file, "resume")
                    saved_files.append((new_resume_meta["storage_path"], "resume", new_resume_meta["stored_filename"]))
            except ValueError as e:
                errors["files"] = str(e)
                for fpath, dtype, sname in saved_files:
                    remove_stored_file(fpath, doc_type=dtype, stored_name=sname)
                saved_files = []
            except RuntimeError as e:
                current_app.logger.error(f"Candidate document upload failed: {e}")
                is_prod = current_app.config.get("APP_ENV") == "production"
                errors["files"] = (
                    "Document upload service failed. Please try again later."
                    if is_prod else str(e)
                )
                for fpath, dtype, sname in saved_files:
                    remove_stored_file(fpath, doc_type=dtype, stored_name=sname)
                saved_files = []

        if errors:
            for field, msg in errors.items():
                flash(msg, "danger")
            return render_template(
                "candidate/my_application.html",
                active_page="application",
                candidate=candidate,
                application=application,
                form_data=request.form,
                errors=errors,
                editable=editable,
                edit_reason=edit_reason
            )

        db = get_db()
        now = datetime.now()

        try:
            if application:
                # Update existing application
                old_photo_to_delete = None
                old_resume_to_delete = None

                photo_orig = application["photo_original_name"]
                photo_stored = application["photo_stored_name"]
                photo_path = application["photo_path"]
                photo_mime = application["photo_mime_type"]
                photo_size = application["photo_size"]

                if new_photo_meta:
                    old_photo_to_delete = (application["photo_path"], application.get("photo_stored_name"))
                    photo_orig = new_photo_meta["original_filename"]
                    photo_stored = new_photo_meta["stored_filename"]
                    photo_path = new_photo_meta["storage_path"]
                    photo_mime = new_photo_meta["mime_type"]
                    photo_size = new_photo_meta["file_size"]

                resume_orig = application["resume_original_name"]
                resume_stored = application["resume_stored_name"]
                resume_path = application["resume_path"]
                resume_mime = application["resume_mime_type"]
                resume_size = application["resume_size"]

                if new_resume_meta:
                    old_resume_to_delete = (application["resume_path"], application.get("resume_stored_name"))
                    resume_orig = new_resume_meta["original_filename"]
                    resume_stored = new_resume_meta["stored_filename"]
                    resume_path = new_resume_meta["storage_path"]
                    resume_mime = new_resume_meta["mime_type"]
                    resume_size = new_resume_meta["file_size"]

                db.execute("""
                    UPDATE applications SET
                        full_name = ?, dob = ?, age = ?, gender = ?, email = ?,
                        mobile = ?, alternate_mobile = ?, address_line1 = ?, address_line2 = ?,
                        city = ?, state = ?, pin = ?, country = ?, qualification = ?, other_qualification = ?,
                        course = ?, institution = ?, passing_year = ?, percentage_cgpa = ?,
                        candidate_type = ?, experience_years = ?, experience_months = ?,
                        company_name = ?, job_title = ?, notice_period = ?, skills = ?,
                        photo_original_name = ?, photo_stored_name = ?, photo_path = ?, photo_mime_type = ?, photo_size = ?,
                        resume_original_name = ?, resume_stored_name = ?, resume_path = ?, resume_mime_type = ?, resume_size = ?,
                        reopened_for_editing = 0,
                        updated_at = ?
                    WHERE id = ?
                """, (
                    cleaned["full_name"], cleaned["dob"], cleaned["age"], cleaned["gender"], cleaned["email"],
                    cleaned["mobile"], cleaned["alternate_mobile"], cleaned["address_line1"], cleaned["address_line2"],
                    cleaned["city"], cleaned["state"], cleaned["pin"], cleaned["country"], cleaned["qualification"], cleaned["other_qualification"],
                    cleaned["course"], cleaned["institution"], cleaned["passing_year"], cleaned["percentage_cgpa"],
                    cleaned["candidate_type"], cleaned["experience_years"], cleaned["experience_months"],
                    cleaned["company_name"], cleaned["job_title"], cleaned["notice_period"], cleaned["skills"],
                    photo_orig, photo_stored, photo_path, photo_mime, photo_size,
                    resume_orig, resume_stored, resume_path, resume_mime, resume_size,
                    now, application["id"]
                ))

                # Log activity in status history
                db.execute("""
                    INSERT INTO application_status_history (application_id, previous_status, new_status, admin_id, remarks, created_at)
                    VALUES (?, ?, ?, NULL, 'Application updated by candidate', ?)
                """, (application["id"], application["application_status"], application["application_status"], now))
                db.commit()

                # Clean up old replaced files safely (only after commit)
                if old_photo_to_delete and old_photo_to_delete[0] != photo_path:
                    remove_stored_file(old_photo_to_delete[0], doc_type="photo", stored_name=old_photo_to_delete[1])
                if old_resume_to_delete and old_resume_to_delete[0] != resume_path:
                    remove_stored_file(old_resume_to_delete[0], doc_type="resume", stored_name=old_resume_to_delete[1])

                flash("Your application has been updated successfully!", "success")
                return redirect(url_for("candidate.my_application"))

            else:
                # Insert new application for this candidate
                app_code = generate_unique_app_id(db)
                cursor = db.execute("""
                    INSERT INTO applications (
                        application_id, candidate_id, full_name, dob, age, gender, email,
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
                        ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?,
                        ?, 'New', '', 0,
                        ?, ?
                    )
                """, (
                    app_code, candidate["id"], cleaned["full_name"], cleaned["dob"], cleaned["age"], cleaned["gender"], cleaned["email"],
                    cleaned["mobile"], cleaned["alternate_mobile"], cleaned["address_line1"], cleaned["address_line2"],
                    cleaned["city"], cleaned["state"], cleaned["pin"], cleaned["country"], cleaned["qualification"], cleaned["other_qualification"],
                    cleaned["course"], cleaned["institution"], cleaned["passing_year"], cleaned["percentage_cgpa"],
                    cleaned["candidate_type"], cleaned["experience_years"], cleaned["experience_months"],
                    cleaned["company_name"], cleaned["job_title"], cleaned["notice_period"], cleaned["skills"],
                    new_photo_meta["original_filename"], new_photo_meta["stored_filename"], new_photo_meta["storage_path"], new_photo_meta["mime_type"], new_photo_meta["file_size"],
                    new_resume_meta["original_filename"], new_resume_meta["stored_filename"], new_resume_meta["storage_path"], new_resume_meta["mime_type"], new_resume_meta["file_size"],
                    cleaned["consent"], now, now
                ))
                new_app_id = cursor.lastrowid
                if not new_app_id:
                    app_row = db.execute("SELECT id FROM applications WHERE application_id = ?", (app_code,)).fetchone()
                    if app_row:
                        new_app_id = app_row["id"]

                # Record status history
                db.execute("""
                    INSERT INTO application_status_history (application_id, previous_status, new_status, admin_id, remarks, created_at)
                    VALUES (?, 'None', 'New', NULL, 'Initial application submitted by candidate', ?)
                """, (new_app_id, now))
                db.commit()

                flash("Application submitted successfully! Your application reference ID is " + app_code, "success")
                return redirect(url_for("candidate.my_application"))

        except Exception as e:
            db.rollback()
            for fpath, dtype, sname in saved_files:
                remove_stored_file(fpath, doc_type=dtype, stored_name=sname)
            current_app.logger.error(f"Candidate application save failed: {e}")
            is_prod = current_app.config.get("APP_ENV") == "production"
            safe_msg = (
                "Unable to save your application right now. Please try again."
                if is_prod else f"Error saving application: {str(e)}"
            )
            flash(safe_msg, "danger")
            return render_template(
                "candidate/my_application.html",
                active_page="application",
                candidate=candidate,
                application=application,
                form_data=request.form,
                errors={"general": safe_msg},
                editable=editable,
                edit_reason=edit_reason
            )

    # Convert application Row to dictionary so template .get() methods function properly
    form_data_dict = dict(application) if application else {
        "full_name": candidate["full_name"],
        "mobile": candidate["mobile"],
        "email": candidate["email"]
    }

    return render_template(
        "candidate/my_application.html",
        active_page="application",
        candidate=candidate,
        application=application,
        form_data=form_data_dict,
        errors={},
        editable=editable,
        edit_reason=edit_reason
    )


# ----------------- Dashboard Section 3: My Profile -----------------

@candidate_bp.route("/profile", methods=["GET", "POST"])
@candidate_required
def profile():
    """Candidate profile view and basic details editor."""
    candidate = get_current_candidate()
    if not candidate:
        logout_candidate()
        return redirect(url_for("candidate_auth.register"))
    application = get_candidate_application(candidate["id"], candidate["mobile"])

    if request.method == "POST":
        cleaned, errors = validate_profile_update(request.form)

        if not errors:
            db = get_db()
            now = datetime.now()
            db.execute("""
                UPDATE candidates
                SET full_name = ?, email = ?, updated_at = ?
                WHERE id = ?
            """, (cleaned["full_name"], cleaned["email"], now, candidate["id"]))

            # Synchronize name/email with application if present
            if application:
                db.execute("""
                    UPDATE applications
                    SET full_name = ?, email = ?, updated_at = ?
                    WHERE id = ?
                """, (cleaned["full_name"], cleaned["email"], now, application["id"]))

            db.commit()
            session["candidate_name"] = cleaned["full_name"]
            flash("Profile details updated successfully.", "success")
            return redirect(url_for("candidate.profile"))
        else:
            for msg in errors.values():
                flash(msg, "danger")

    return render_template(
        "candidate/profile.html",
        active_page="profile",
        candidate=candidate,
        application=application
    )


# ----------------- Dashboard Section 4: Application Status -----------------

@candidate_bp.route("/status")
@candidate_required
def status():
    """Visual application timeline and evaluation status."""
    candidate = get_current_candidate()
    if not candidate:
        logout_candidate()
        return redirect(url_for("candidate_auth.register"))
    application = get_candidate_application(candidate["id"], candidate["mobile"])

    history = []
    if application:
        db = get_db()
        history = db.execute("""
            SELECT * FROM application_status_history
            WHERE application_id = ?
            ORDER BY created_at DESC
        """, (application["id"],)).fetchall()

    return render_template(
        "candidate/status.html",
        active_page="status",
        candidate=candidate,
        application=application,
        history=history
    )



