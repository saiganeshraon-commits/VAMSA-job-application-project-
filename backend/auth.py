import hmac
import secrets
from datetime import datetime
from functools import wraps
from urllib.parse import urljoin, urlparse
from flask import session, redirect, url_for, flash, request, abort, g
from backend.database import get_db


def is_safe_redirect_url(target):
    """Return True only when target is a relative same-origin path without scheme/host/backslash tricks."""
    if not target or not isinstance(target, str):
        return False
    candidate = target.strip()
    if not candidate or "\\" in candidate or any(ord(ch) < 32 for ch in candidate):
        return False
    if not candidate.startswith("/") or candidate.startswith("//"):
        return False
    parsed = urlparse(candidate)
    if parsed.scheme or parsed.netloc:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, candidate))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


def get_safe_redirect_url(target, fallback):
    """Return validated local redirect target or safe fallback URL."""
    if is_safe_redirect_url(target):
        return target.strip()
    return fallback

# Login rate limiting: IP/username -> list of failed attempt timestamps
LOGIN_ATTEMPTS = {}
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 600  # 10 minutes

def get_csrf_token():
    """Retrieve or generate CSRF token stored in session."""
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(32)
    return session["_csrf_token"]

def validate_csrf(token):
    """Validate submitted CSRF token against session."""
    expected = session.get("_csrf_token")
    if not expected or not token:
        return False
    return hmac.compare_digest(str(expected), str(token))

def check_csrf():
    """Verify CSRF token for unsafe HTTP methods."""
    from flask import current_app
    if current_app and current_app.config.get("TESTING") and not current_app.config.get("WTF_CSRF_ENABLED", True):
        return

    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        # Check form data, then JSON payload, then headers
        token = (
            request.form.get("csrf_token") or
            (request.is_json and request.get_json(silent=True) and request.get_json(silent=True).get("csrf_token")) or
            request.headers.get("X-CSRF-Token")
        )
        if not validate_csrf(token):
            abort(400, description="Invalid or missing CSRF token.")

def is_rate_limited(identifier):
    """Check if identifier (IP or username) is rate limited for login."""
    now = datetime.now().timestamp()
    attempts = LOGIN_ATTEMPTS.get(identifier, [])
    # Filter attempts within lockout window
    valid_attempts = [t for t in attempts if now - t < LOCKOUT_SECONDS]
    LOGIN_ATTEMPTS[identifier] = valid_attempts
    return len(valid_attempts) >= MAX_FAILED_ATTEMPTS

def record_failed_login(identifier):
    """Record a failed login attempt for rate limiting."""
    now = datetime.now().timestamp()
    if identifier not in LOGIN_ATTEMPTS:
        LOGIN_ATTEMPTS[identifier] = []
    LOGIN_ATTEMPTS[identifier].append(now)

def clear_failed_logins(identifier):
    """Clear failed login attempts on successful authentication."""
    LOGIN_ATTEMPTS.pop(identifier, None)

# ----------------- Candidate Session Helpers -----------------

def login_candidate(candidate_id, mobile, full_name):
    """Establish authenticated candidate session."""
    session.clear()
    session["candidate_id"] = candidate_id
    session["candidate_mobile"] = mobile
    session["candidate_name"] = full_name
    session["is_candidate"] = True
    session.permanent = True
    session["_csrf_token"] = secrets.token_hex(32)

def logout_candidate():
    """Clear candidate session."""
    session.clear()

def is_candidate_logged_in():
    """Return True if session has active candidate credentials."""
    return bool(session.get("is_candidate") and session.get("candidate_id"))

def get_current_candidate():
    """Get current active candidate record from database; auto-logout if missing or suspended."""
    if not is_candidate_logged_in():
        return None
    db = get_db()
    candidate = db.execute(
        "SELECT id, full_name, mobile, email, status, created_at, updated_at FROM candidates WHERE id = ?",
        (session["candidate_id"],)
    ).fetchone()
    if not candidate or candidate["status"] != "Active":
        logout_candidate()
        return None
    return candidate

def candidate_required(f):
    """Decorator to protect candidate-only routes and enforce active account sessions."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not is_candidate_logged_in():
            flash("Please create an account to access your candidate dashboard.", "warning")
            return redirect(url_for("candidate_auth.register", next=request.path))
        if not get_current_candidate():
            flash("Your session has ended because this account is no longer active.", "warning")
            return redirect(url_for("candidate_auth.register"))
        return f(*args, **kwargs)
    return decorated_function

# ----------------- Admin Session Helpers -----------------

def login_admin(admin_id, username):
    """Establish authenticated admin session."""
    session.clear()
    session["admin_id"] = admin_id
    session["admin_username"] = username
    session["is_admin"] = True
    session.permanent = True
    # Refresh CSRF
    session["_csrf_token"] = secrets.token_hex(32)
    
    # Update last login
    db = get_db()
    db.execute("UPDATE admins SET last_login = ? WHERE id = ?", (datetime.now(), admin_id))
    db.commit()

def logout_admin():
    """Clear admin session."""
    session.clear()

def is_admin_logged_in():
    """Return True if session has active admin credentials."""
    return bool(session.get("is_admin") and session.get("admin_id"))

def get_current_admin():
    """Get current admin record if logged in."""
    if not is_admin_logged_in():
        return None
    db = get_db()
    return db.execute("SELECT id, username, created_at, last_login FROM admins WHERE id = ?", 
                      (session["admin_id"],)).fetchone()

def admin_required(f):
    """Decorator to protect admin-only routes."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not is_admin_logged_in():
            flash("Administrator login required to access this resource.", "warning")
            return redirect(url_for("admin.login", next=request.path))
        return f(*args, **kwargs)
    return decorated_function

def log_admin_activity(admin_id, action, description):
    """Append entry to admin activity audit log."""
    try:
        db = get_db()
        db.execute(
            "INSERT INTO admin_activity_logs (admin_id, action, description) VALUES (?, ?, ?)",
            (admin_id, action, description)
        )
        db.commit()
    except Exception as e:
        print(f"Failed to log admin activity: {e}")


