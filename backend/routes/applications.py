import uuid
from datetime import datetime
from flask import (
    Blueprint, render_template, request, redirect, url_for,
    flash, abort, current_app
)
from backend.database import get_db
from backend.validation import validate_application_form
from backend.upload_handler import save_uploaded_document, remove_stored_file

applications_bp = Blueprint("applications", __name__)

def generate_unique_app_id(db):
    """Generate a clean, collision-free application ID."""
    year = datetime.now().year
    while True:
        code = f"APP-{year}-{uuid.uuid4().hex[:6].upper()}"
        exists = db.execute("SELECT id FROM applications WHERE application_id = ?", (code,)).fetchone()
        if not exists:
            return code

@applications_bp.route("/", methods=["GET", "POST"])
@applications_bp.route("/apply", methods=["GET", "POST"])
def index():
    """Simple Job Application Form (Google Forms Style)."""
    if request.method == "POST":
        cleaned, errors = validate_application_form(request.form)

        # File validation
        photo_file = request.files.get("photo")
        resume_file = request.files.get("resume")

        if not photo_file or not photo_file.filename:
            errors["photo"] = "Applicant photograph is mandatory."
        if not resume_file or not resume_file.filename:
            errors["resume"] = "Applicant resume file is mandatory."

        saved_files = []
        photo_meta = None
        resume_meta = None

        if not errors:
            try:
                photo_meta = save_uploaded_document(photo_file, "photo")
                saved_files.append((photo_meta["storage_path"], "photo", photo_meta["stored_filename"]))

                resume_meta = save_uploaded_document(resume_file, "resume")
                saved_files.append((resume_meta["storage_path"], "resume", resume_meta["stored_filename"]))
            except ValueError as e:
                errors["files"] = str(e)
                for fpath, dtype, sname in saved_files:
                    remove_stored_file(fpath, doc_type=dtype, stored_name=sname)
                saved_files = []
            except RuntimeError as e:
                current_app.logger.error(f"Application file upload failed: {e}")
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
            return render_template("applicant/index.html", form_data=request.form, errors=errors)

        # Insert application record into SQLite
        db = get_db()
        try:
            app_code = generate_unique_app_id(db)
            now = datetime.now()
            from flask import session
            candidate_id = session.get("candidate_id")

            cursor = db.execute("""
                INSERT INTO applications (
                    application_id, candidate_id, full_name, dob, age, gender, email,
                    mobile, alternate_mobile, address_line1, address_line2,
                    city, state, pin, country, qualification, other_qualification,
                    course, institution, passing_year, percentage_cgpa,
                    candidate_type, experience_years, experience_months,
                    company_name, job_title, notice_period, skills,
                    photo_original_name, photo_stored_name, photo_path,
                    photo_mime_type, photo_size,
                    resume_original_name, resume_stored_name, resume_path,
                    resume_mime_type, resume_size,
                    consent, application_status, admin_remarks, reopened_for_editing,
                    submitted_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?,
                    ?, ?, ?,
                    ?, ?,
                    ?, 'New', '', 0,
                    ?, ?
                )
            """, (
                app_code, candidate_id, cleaned["full_name"], cleaned["dob"], cleaned["age"], cleaned["gender"], cleaned["email"],
                cleaned["mobile"], cleaned["alternate_mobile"], cleaned["address_line1"], cleaned["address_line2"],
                cleaned["city"], cleaned["state"], cleaned["pin"], cleaned["country"], cleaned["qualification"], cleaned["other_qualification"],
                cleaned["course"], cleaned["institution"], cleaned["passing_year"], cleaned["percentage_cgpa"],
                cleaned["candidate_type"], cleaned["experience_years"], cleaned["experience_months"],
                cleaned["company_name"], cleaned["job_title"], cleaned["notice_period"], cleaned["skills"],
                photo_meta["original_filename"], photo_meta["stored_filename"], photo_meta["storage_path"],
                photo_meta["mime_type"], photo_meta["file_size"],
                resume_meta["original_filename"], resume_meta["stored_filename"], resume_meta["storage_path"],
                resume_meta["mime_type"], resume_meta["file_size"],
                cleaned["consent"], now, now
            ))
            new_app_id = cursor.lastrowid
            if not new_app_id:
                app_row = db.execute("SELECT id FROM applications WHERE application_id = ?", (app_code,)).fetchone()
                if app_row:
                    new_app_id = app_row["id"]

            # Add status history record
            db.execute("""
                INSERT INTO application_status_history (application_id, previous_status, new_status, admin_id, remarks, created_at)
                VALUES (?, 'None', 'New', NULL, 'Application submitted', ?)
            """, (new_app_id, now))
            db.commit()

            return redirect(url_for("applications.success", app_code=app_code))

        except Exception as e:
            db.rollback()
            for fpath, dtype, sname in saved_files:
                remove_stored_file(fpath, doc_type=dtype, stored_name=sname)
            current_app.logger.error(f"Application submission failed: {e}")
            is_prod = current_app.config.get("APP_ENV") == "production"
            safe_msg = (
                "Submission failed due to a temporary server error. Please try again."
                if is_prod else f"Submission failed due to a database error: {str(e)}"
            )
            flash(safe_msg, "danger")
            return render_template("applicant/index.html", form_data=request.form, errors={"general": safe_msg})

    return render_template("applicant/index.html", form_data={}, errors={})

@applications_bp.route("/success/<app_code>")
def success(app_code):
    """Application submission confirmation page."""
    db = get_db()
    application = db.execute("SELECT * FROM applications WHERE application_id = ?", (app_code,)).fetchone()
    if not application:
        abort(404, description="Application confirmation not found.")

    return render_template("applicant/success.html", application=application)
