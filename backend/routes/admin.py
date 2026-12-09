import csv
import io
import math
from datetime import datetime, date, timedelta
from flask import (
    Blueprint, render_template, request, redirect, url_for, 
    flash, session, abort, make_response, current_app
)
from werkzeug.security import check_password_hash
from backend.database import get_db
from backend.auth import (
    login_admin, logout_admin, is_admin_logged_in, admin_required,
    is_rate_limited, record_failed_login, clear_failed_logins,
    get_safe_redirect_url
)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_csv_cell(value):
    """Neutralize spreadsheet formula triggers in exported CSV cells."""
    if value is None:
        return ""
    text = str(value)
    if text and (text[0] in _CSV_FORMULA_PREFIXES or text.lstrip()[:1] in ("=", "+", "-", "@")):
        return "'" + text
    return text

# ----------------- Admin Authentication -----------------

@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    """Administrator login."""
    if is_admin_logged_in():
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        next_url = get_safe_redirect_url(request.args.get("next"), url_for("admin.dashboard"))

        ip_key = f"admin_login_{request.remote_addr}_{username}"
        if is_rate_limited(ip_key):
            flash("Too many failed login attempts. Please wait 10 minutes.", "danger")
            return render_template("admin/login.html", username=username)

        db = get_db()
        admin = db.execute("SELECT * FROM admins WHERE username = ?", (username,)).fetchone()

        if admin and check_password_hash(admin["password_hash"], password):
            clear_failed_logins(ip_key)
            login_admin(admin["id"], admin["username"])
            flash(f"Signed in successfully as {admin['username']}.", "success")
            return redirect(next_url)
        else:
            record_failed_login(ip_key)
            flash("Invalid administrator credentials.", "danger")

    return render_template("admin/login.html")

@admin_bp.route("/logout")
def logout():
    """Administrator logout."""
    logout_admin()
    flash("You have been signed out.", "info")
    return redirect(url_for("admin.login"))

# ----------------- Admin Dashboard -----------------

@admin_bp.route("/")
@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    """Admin Dashboard with 4 summary cards and recent applications."""
    db = get_db()
    today_start = datetime.combine(date.today(), datetime.min.time())
    tomorrow_start = today_start + timedelta(days=1)

    total_apps = db.execute("SELECT COUNT(*) FROM applications").fetchone()[0]
    today_apps = db.execute(
        "SELECT COUNT(*) FROM applications WHERE submitted_at >= ? AND submitted_at < ?",
        (today_start, tomorrow_start)
    ).fetchone()[0]
    fresher_apps = db.execute(
        "SELECT COUNT(*) FROM applications WHERE candidate_type = 'Fresher'"
    ).fetchone()[0]
    experienced_apps = db.execute(
        "SELECT COUNT(*) FROM applications WHERE candidate_type = 'Experienced'"
    ).fetchone()[0]

    stats = {
        "total": total_apps,
        "today": today_apps,
        "freshers": fresher_apps,
        "experienced": experienced_apps
    }

    # Latest 8 applications
    recent_applications = db.execute("""
        SELECT * FROM applications
        ORDER BY submitted_at DESC
        LIMIT 8
    """).fetchall()

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        recent_applications=recent_applications
    )

# ----------------- All Applications Table -----------------

@admin_bp.route("/applications")
@admin_required
def applications_list():
    """All applications table with search, filters, sorting and pagination."""
    db = get_db()

    q = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    qualification = request.args.get("qualification", "").strip()
    candidate_type = request.args.get("candidate_type", "").strip()
    sort = request.args.get("sort", "newest").strip()
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    per_page = 15

    base_sql = "FROM applications WHERE 1=1"
    params = []

    if q:
        base_sql += """ AND (
            LOWER(application_id) LIKE LOWER(?) OR
            LOWER(full_name) LIKE LOWER(?) OR
            LOWER(email) LIKE LOWER(?) OR
            LOWER(mobile) LIKE LOWER(?) OR
            LOWER(city) LIKE LOWER(?)
        )"""
        term = f"%{q}%"
        params.extend([term, term, term, term, term])

    if status:
        base_sql += " AND application_status = ?"
        params.append(status)

    if qualification:
        base_sql += " AND qualification = ?"
        params.append(qualification)

    if candidate_type:
        base_sql += " AND candidate_type = ?"
        params.append(candidate_type)

    # Count matching
    total_matching = db.execute("SELECT COUNT(*) " + base_sql, params).fetchone()[0]
    total_pages = max(1, math.ceil(total_matching / per_page))

    # Sort
    if sort == "oldest":
        order_clause = " ORDER BY submitted_at ASC"
    else:
        order_clause = " ORDER BY submitted_at DESC"

    limit_clause = " LIMIT ? OFFSET ?"
    query_params = list(params) + [per_page, (page - 1) * per_page]

    applications = db.execute(
        f"SELECT * {base_sql} {order_clause} {limit_clause}",
        query_params
    ).fetchall()

    qualifications = [
        "10th", "12th / Intermediate", "ITI", "Diploma",
        "Bachelor's Degree", "Master's Degree", "Doctorate", "Other"
    ]
    statuses = ["New", "Under Review", "Shortlisted", "Selected", "Rejected"]

    return render_template(
        "admin/applications.html",
        applications=applications,
        total_matching=total_matching,
        page=page,
        total_pages=total_pages,
        qualifications=qualifications,
        statuses=statuses,
        selected_q=q,
        selected_status=status,
        selected_qual=qualification,
        selected_type=candidate_type,
        selected_sort=sort
    )

# ----------------- Individual Application Details -----------------

@admin_bp.route("/applications/<int:app_id>")
@admin_required
def application_details(app_id):
    """View complete details for an individual application."""
    db = get_db()
    application = db.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if not application:
        abort(404, description="Application not found.")

    # Candidate account details if linked
    candidate = None
    if application["candidate_id"]:
        candidate = db.execute("SELECT * FROM candidates WHERE id = ?", (application["candidate_id"],)).fetchone()
    if not candidate and application["mobile"]:
        candidate = db.execute("SELECT * FROM candidates WHERE mobile = ?", (application["mobile"],)).fetchone()

    # Status transition history
    history = db.execute("""
        SELECT h.*, a.username as admin_username
        FROM application_status_history h
        LEFT JOIN admins a ON h.admin_id = a.id
        WHERE h.application_id = ?
        ORDER BY h.created_at DESC
    """, (app_id,)).fetchall()

    statuses = ["New", "Under Review", "Shortlisted", "Selected", "Rejected"]

    return render_template(
        "admin/application_details.html",
        application=application,
        candidate=candidate,
        history=history,
        statuses=statuses
    )

@admin_bp.route("/applications/<int:app_id>/status", methods=["POST"])
@admin_required
def update_status(app_id):
    """Update status and remarks for an application."""
    db = get_db()
    application = db.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if not application:
        abort(404, description="Application not found.")

    old_status = application["application_status"]
    new_status = request.form.get("status", "").strip()
    remarks = request.form.get("remarks", "").strip()
    valid_statuses = {"New", "Under Review", "Shortlisted", "Selected", "Rejected"}

    if new_status in valid_statuses:
        # Reset reopened_for_editing if locked under evaluation
        reopen_flag = 0 if new_status in ("Under Review", "Shortlisted", "Selected", "Rejected") else application["reopened_for_editing"]
        now = datetime.now()

        db.execute("""
            UPDATE applications 
            SET application_status = ?, admin_remarks = ?, reopened_for_editing = ?, updated_at = ?
            WHERE id = ?
        """, (new_status, remarks, reopen_flag, now, app_id))

        admin_id = session.get("admin_id")
        db.execute("""
            INSERT INTO application_status_history (application_id, previous_status, new_status, admin_id, remarks, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (app_id, old_status, new_status, admin_id, remarks, now))

        db.commit()
        flash(f"Application status updated to '{new_status}'.", "success")

    return redirect(url_for("admin.application_details", app_id=app_id))

@admin_bp.route("/applications/<int:app_id>/reopen", methods=["POST"])
@admin_required
def reopen_application(app_id):
    """Unlock an application for candidate modification."""
    db = get_db()
    application = db.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if not application:
        abort(404, description="Application not found.")

    now = datetime.now()
    db.execute("""
        UPDATE applications 
        SET reopened_for_editing = 1, updated_at = ?
        WHERE id = ?
    """, (now, app_id))

    admin_id = session.get("admin_id")
    db.execute("""
        INSERT INTO application_status_history (application_id, previous_status, new_status, admin_id, remarks, created_at)
        VALUES (?, ?, ?, ?, 'Administrator unlocked application for candidate editing', ?)
    """, (app_id, application["application_status"], application["application_status"], admin_id, now))

    db.commit()
    flash(f"Application {application['application_id']} has been reopened for candidate editing.", "success")
    return redirect(url_for("admin.application_details", app_id=app_id))

@admin_bp.route("/applications/<int:app_id>/delete", methods=["POST"])
@admin_required
def delete_application(app_id):
    """
    Permanently delete an application, associated evaluation history, and uploaded files.
    Logs an independent audit entry in application_deletion_audit.
    Does NOT delete the candidate account.
    """
    admin_id = session.get("admin_id")
    admin_user = session.get("admin_username") or "admin"
    db = get_db()

    application = db.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if not application:
        abort(404, description="Application not found.")

    app_code = application["application_id"]
    applicant_name = application["full_name"]
    photo_path = application["photo_path"]
    resume_path = application["resume_path"]

    try:
        now = datetime.now()

        # 1. Record independent deletion audit log (survives deletion, no sensitive documents)
        db.execute("""
            INSERT INTO application_deletion_audit (
                application_id, admin_id, admin_username, applicant_name, reason, deleted_at
            ) VALUES (?, ?, ?, ?, 'Permanent administrator deletion', ?)
        """, (app_code, admin_id, admin_user, applicant_name, now))

        # 2. Delete related application status history
        db.execute("DELETE FROM application_status_history WHERE application_id = ?", (app_id,))

        # 3. Permanently delete application record (candidate account is preserved)
        db.execute("DELETE FROM applications WHERE id = ?", (app_id,))
        db.commit()

        # 4. Remove associated uploaded files from Supabase Storage and local storage (single clean call per document)
        from backend.upload_handler import remove_stored_file

        remove_stored_file(
            photo_path,
            doc_type="photo",
            stored_name=application.get("photo_stored_name"),
        )
        remove_stored_file(
            resume_path,
            doc_type="resume",
            stored_name=application.get("resume_stored_name"),
        )

        flash(f"Application {app_code} ({applicant_name}) has been permanently deleted.", "success")
    except Exception as e:
        db.rollback()
        current_app.logger.error(f"Permanent deletion error for application {app_id}: {e}")
        is_prod = current_app.config.get("APP_ENV") == "production"
        safe_msg = (
            "An error occurred while deleting the application. Please check server logs."
            if is_prod else f"An error occurred while deleting application: {str(e)}"
        )
        flash(safe_msg, "danger")

    return redirect(url_for("admin.applications_list"))

@admin_bp.route("/applications/<int:app_id>/print")
@admin_required
def print_application(app_id):
    """Print-friendly individual application summary view."""
    db = get_db()
    application = db.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if not application:
        abort(404, description="Application not found.")

    return render_template("admin/print_details.html", application=application)

@admin_bp.route("/export/csv")
@admin_required
def export_csv():
    """Export application records to CSV."""
    db = get_db()
    status_filter = request.args.get("status", "").strip()

    sql = "SELECT * FROM applications"
    params = []
    if status_filter:
        sql += " WHERE application_status = ?"
        params.append(status_filter)

    sql += " ORDER BY submitted_at DESC"
    rows = db.execute(sql, params).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Application ID", "Full Name", "DOB", "Age", "Gender",
        "Email", "Mobile", "Alternate Mobile",
        "Address 1", "Address 2", "City", "State", "PIN", "Country",
        "Qualification", "Other Qualification", "Course", "Institution", "Passing Year", "Percentage/CGPA",
        "Candidate Type", "Experience Years", "Experience Months", "Company Name", "Job Title", "Notice Period", "Skills",
        "Photo Original Name", "Resume Original Name",
        "Status", "Admin Remarks", "Submitted At"
    ])

    for r in rows:
        raw_row = [
            r["application_id"], r["full_name"], r["dob"], r["age"], r["gender"],
            r["email"], r["mobile"], r["alternate_mobile"] or "",
            r["address_line1"], r["address_line2"] or "", r["city"], r["state"], r["pin"], r["country"],
            r["qualification"], r["other_qualification"] or "", r["course"] or "", r["institution"], r["passing_year"], r["percentage_cgpa"] or "",
            r["candidate_type"], r["experience_years"], r["experience_months"], r["company_name"] or "", r["job_title"] or "", r["notice_period"] or "", r["skills"],
            r["photo_original_name"], r["resume_original_name"],
            r["application_status"], r["admin_remarks"] or "", r["submitted_at"]
        ]
        writer.writerow([_sanitize_csv_cell(col) for col in raw_row])

    csv_data = output.getvalue()
    filename = f"applications_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

    response = make_response(csv_data)
    response.headers["Content-Disposition"] = f"attachment; filename={filename}"
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    return response
