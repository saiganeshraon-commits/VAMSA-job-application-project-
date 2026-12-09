import secrets
from datetime import datetime
from flask import (
    Blueprint, render_template, request, redirect, url_for,
    flash, session
)
from werkzeug.security import generate_password_hash
from backend.database import get_db
from backend.auth import is_rate_limited, record_failed_login, clear_failed_logins
from backend.otp_service import create_and_dispatch_otp, verify_otp_submission

otp_bp = Blueprint("otp", __name__)

@otp_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    """Step 1: Enter registered mobile to receive WhatsApp OTP."""
    if request.method == "POST":
        mobile = request.form.get("mobile", "").strip()

        if not mobile:
            flash("Please enter your registered mobile number.", "danger")
            return render_template("candidate/forgot_password.html", mobile=mobile)

        ip_key = f"otp_request_{request.remote_addr}"
        if is_rate_limited(ip_key):
            flash("Too many requests. Please wait a few minutes before trying again.", "danger")
            return render_template("candidate/forgot_password.html", mobile=mobile)

        db = get_db()
        candidate = db.execute("SELECT id, mobile, full_name FROM candidates WHERE mobile = ?", (mobile,)).fetchone()

        if not candidate:
            # Also check if mobile exists in applications
            app_match = db.execute("SELECT id, mobile, full_name FROM applications WHERE mobile = ?", (mobile,)).fetchone()
            if not app_match:
                flash("No candidate account found with this mobile number. Please check or register a new account.", "danger")
                return render_template("candidate/forgot_password.html", mobile=mobile)

        result = create_and_dispatch_otp(mobile)

        session["reset_mobile"] = mobile
        session["reset_dev_otp"] = result.get("dev_otp")

        if result.get("is_dev"):
            flash("A 6-digit verification code has been generated. (Running in development mode)", "info")
        else:
            flash("A 6-digit verification code has been dispatched to your WhatsApp number.", "success")

        return redirect(url_for("otp.verify_otp"))

    return render_template("candidate/forgot_password.html")


@otp_bp.route("/verify-otp", methods=["GET", "POST"])
def verify_otp():
    """Step 2: Enter and verify the 6-digit OTP."""
    mobile = session.get("reset_mobile")
    if not mobile:
        flash("Please initiate password reset by entering your mobile number.", "warning")
        return redirect(url_for("otp.forgot_password"))

    dev_otp = session.get("reset_dev_otp")

    if request.method == "POST":
        otp = request.form.get("otp", "").strip()

        if not otp or len(otp) != 6 or not otp.isdigit():
            flash("Please enter the complete 6-digit numeric OTP.", "danger")
            return render_template("candidate/verify_otp.html", mobile=mobile, dev_otp=dev_otp)

        is_valid, error_msg = verify_otp_submission(mobile, otp)

        if is_valid:
            session["reset_authorized_mobile"] = mobile
            session["reset_token"] = secrets.token_hex(16)
            session.pop("reset_dev_otp", None)
            flash("OTP verified successfully. Please choose a new password.", "success")
            return redirect(url_for("otp.reset_password"))
        else:
            flash(error_msg, "danger")
            return render_template("candidate/verify_otp.html", mobile=mobile, dev_otp=dev_otp)

    return render_template("candidate/verify_otp.html", mobile=mobile, dev_otp=dev_otp)


@otp_bp.route("/resend-otp", methods=["POST"])
def resend_otp():
    """Resend OTP to the mobile currently in reset session."""
    mobile = session.get("reset_mobile")
    if not mobile:
        flash("Session expired. Please enter your mobile number again.", "warning")
        return redirect(url_for("otp.forgot_password"))

    result = create_and_dispatch_otp(mobile)
    session["reset_dev_otp"] = result.get("dev_otp")

    if result.get("is_dev"):
        flash("A new 6-digit OTP has been generated (Development mode).", "info")
    else:
        flash("A new OTP has been dispatched to your WhatsApp number.", "success")

    return redirect(url_for("otp.verify_otp"))


@otp_bp.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    """Step 3: Set new password after successful OTP verification."""
    mobile = session.get("reset_authorized_mobile")
    token = session.get("reset_token")

    if not mobile or not token:
        flash("Unauthorized access. Please verify your OTP first.", "danger")
        return redirect(url_for("otp.forgot_password"))

    if request.method == "POST":
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not new_password or len(new_password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template("candidate/reset_password.html")

        if new_password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("candidate/reset_password.html")

        db = get_db()
        hashed = generate_password_hash(new_password)
        now = datetime.now()

        # Update candidate password
        candidate = db.execute("SELECT id FROM candidates WHERE mobile = ?", (mobile,)).fetchone()
        if candidate:
            db.execute(
                "UPDATE candidates SET password_hash = ?, updated_at = ? WHERE id = ?",
                (hashed, now, candidate["id"])
            )
            db.commit()
        else:
            # Candidate existed in applications but not candidates table
            app_rec = db.execute("SELECT full_name, email FROM applications WHERE mobile = ?", (mobile,)).fetchone()
            name = app_rec["full_name"] if app_rec else "Candidate"
            email = app_rec["email"] if app_rec else ""
            cursor = db.execute("""
                INSERT INTO candidates (full_name, mobile, email, password_hash, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'Active', ?, ?)
            """, (name, mobile, email, hashed, now, now))
            new_cand_id = cursor.lastrowid
            db.execute("UPDATE applications SET candidate_id = ? WHERE mobile = ?", (new_cand_id, mobile))
            db.commit()

        # Clear reset session
        session.pop("reset_mobile", None)
        session.pop("reset_authorized_mobile", None)
        session.pop("reset_token", None)
        session.pop("reset_dev_otp", None)

        flash("Your password has been reset successfully. Please log in with your new password.", "success")
        return redirect(url_for("candidate_auth.login"))

    return render_template("candidate/reset_password.html")
