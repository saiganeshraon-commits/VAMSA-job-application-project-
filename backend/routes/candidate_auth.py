import re
from datetime import datetime
from flask import (
    Blueprint, render_template, request, redirect, url_for,
    flash, session, current_app
)
from werkzeug.security import generate_password_hash, check_password_hash
from backend.database import get_db
from backend.auth import (
    login_candidate, logout_candidate, is_candidate_logged_in,
    get_current_candidate, get_safe_redirect_url,
    is_admin_logged_in, is_rate_limited, record_failed_login,
    clear_failed_logins
)
from backend.validation import (
    validate_candidate_registration, validate_candidate_login
)

candidate_auth_bp = Blueprint("candidate_auth", __name__)

@candidate_auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """
    Candidate Login route.
    Candidate login interface is removed: GET requests redirect to application form.
    POST requests securely establish candidate session when valid credentials are submitted.
    """
    if get_current_candidate():
        return redirect(url_for("candidate.dashboard"))
    if is_admin_logged_in():
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        cleaned, errors = validate_candidate_login(request.form)
        mobile = cleaned.get("mobile", "").strip()
        password = cleaned.get("password", "")

        ip_key = f"cand_login_{request.remote_addr}_{mobile}"
        if is_rate_limited(ip_key):
            flash("Too many failed attempts. Please wait 10 minutes before trying again.", "danger")
            return redirect(url_for("candidate_auth.register"))

        if not errors:
            db = get_db()
            candidate = db.execute(
                "SELECT * FROM candidates WHERE mobile = ?", (mobile,)
            ).fetchone()

            if candidate and check_password_hash(candidate["password_hash"], password):
                if candidate["status"] != "Active":
                    flash("Your candidate account is suspended. Please contact recruitment support.", "danger")
                    return redirect(url_for("candidate_auth.register"))

                clear_failed_logins(ip_key)
                login_candidate(candidate["id"], candidate["mobile"], candidate["full_name"])
                flash(f"Welcome back, {candidate['full_name']}!", "success")
                next_url = get_safe_redirect_url(request.args.get("next"), url_for("candidate.dashboard"))
                return redirect(next_url)
            else:
                record_failed_login(ip_key)
                errors["general"] = "Invalid mobile number or password."
                flash("Invalid mobile number or password.", "danger")
        else:
            for msg in errors.values():
                flash(msg, "danger")

        return redirect(url_for("candidate_auth.register"))

    # Candidate login page is removed; direct navigation to /login redirects to application form
    return redirect(url_for("applications.index"))


@candidate_auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Candidate account registration."""
    if get_current_candidate():
        return redirect(url_for("candidate.dashboard"))
    if is_admin_logged_in():
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        cleaned, errors = validate_candidate_registration(request.form)
        mobile = cleaned.get("mobile", "").strip()

        ip_key = f"cand_reg_{request.remote_addr}"
        login_key = f"cand_login_{request.remote_addr}_{mobile}"
        if is_rate_limited(ip_key) or (mobile and is_rate_limited(login_key)):
            flash("Too many registration or login attempts. Please wait a few minutes.", "danger")
            return render_template("candidate/auth.html", reg_data=request.form)

        if not errors:
            db = get_db()
            existing = db.execute("SELECT * FROM candidates WHERE mobile = ?", (mobile,)).fetchone()
            if existing:
                # If password matches, verify account status before signing in
                if check_password_hash(existing["password_hash"], cleaned.get("password", "")):
                    if existing["status"] != "Active":
                        errors["general"] = "Your candidate account is suspended. Please contact recruitment support."
                        flash(errors["general"], "danger")
                    else:
                        clear_failed_logins(ip_key)
                        clear_failed_logins(login_key)
                        login_candidate(existing["id"], existing["mobile"], existing["full_name"])
                        flash(f"Welcome back, {existing['full_name']}!", "success")
                        next_url = get_safe_redirect_url(request.args.get("next"), url_for("candidate.dashboard"))
                        return redirect(next_url)
                else:
                    record_failed_login(login_key)
                    errors["mobile"] = "An account with this mobile number already exists."
                    flash("An account with this mobile number already exists.", "warning")
            else:
                try:
                    hashed_pw = generate_password_hash(cleaned["password"])
                    now = datetime.now()
                    cursor = db.execute("""
                        INSERT INTO candidates (full_name, mobile, email, password_hash, status, created_at, updated_at)
                        VALUES (?, ?, ?, ?, 'Active', ?, ?)
                    """, (cleaned["full_name"], mobile, cleaned["email"], hashed_pw, now, now))
                    candidate_id = cursor.lastrowid
                    if not candidate_id:
                        cand_row = db.execute("SELECT id FROM candidates WHERE mobile = ?", (mobile,)).fetchone()
                        if cand_row:
                            candidate_id = cand_row["id"]

                    # Check if an application was previously submitted with this mobile and link it
                    db.execute("""
                        UPDATE applications
                        SET candidate_id = ?
                        WHERE mobile = ? AND (candidate_id IS NULL OR candidate_id = 0)
                    """, (candidate_id, mobile))
                    db.commit()

                    clear_failed_logins(ip_key)
                    login_candidate(candidate_id, mobile, cleaned["full_name"])
                    flash("Account created successfully! Welcome to your Job Application Portal.", "success")
                    return redirect(url_for("candidate.dashboard"))
                except Exception as e:
                    db.rollback()
                    current_app.logger.error(f"Candidate registration failed: {e}")
                    is_prod = current_app.config.get("APP_ENV") == "production"
                    safe_msg = (
                        "Registration failed due to a temporary server error. Please try again."
                        if is_prod else f"Registration failed: {str(e)}"
                    )
                    flash(safe_msg, "danger")
                    errors["general"] = safe_msg
        else:
            for msg in errors.values():
                flash(msg, "danger")

        return render_template(
            "candidate/auth.html",
            reg_data=request.form,
            reg_errors=errors
        )

    return render_template("candidate/auth.html", reg_data={})


@candidate_auth_bp.route("/logout")
def logout():
    """Sign out the current candidate and redirect to application form."""
    logout_candidate()
    flash("You have been signed out.", "info")
    return redirect(url_for("applications.index"))
