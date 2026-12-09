import os
from flask import Flask, render_template, request, jsonify, abort
from werkzeug.middleware.proxy_fix import ProxyFix
from config import Config
from backend.database import init_db, close_db, get_db
from backend.supabase_storage import validate_supabase_storage_config
from backend.auth import (
    get_csrf_token, check_csrf, is_admin_logged_in, get_current_admin,
    is_candidate_logged_in, get_current_candidate
)
from backend.routes.applications import applications_bp
from backend.routes.admin import admin_bp
from backend.routes.documents import documents_bp
from backend.routes.candidate_auth import candidate_auth_bp
from backend.routes.candidate_dashboard import candidate_bp

_INSECURE_SECRET_KEYS = {
    "",
    "vamsa_dev_secret_key_change_in_production",
    "vamsa_portal_super_secret_key_change_me_in_production",
    "change-me",
    "changeme",
    "your_secret_key",
}


def _validate_production_app_config(app):
    """Fail fast when production runs with insecure or missing core Flask settings."""
    if app.config.get("APP_ENV") != "production" or app.config.get("TESTING"):
        return

    secret = str(app.config.get("SECRET_KEY") or "").strip()
    if secret in _INSECURE_SECRET_KEYS or len(secret) < 16:
        raise RuntimeError(
            "Production startup blocked: configure a strong, unique SECRET_KEY "
            "(at least 16 characters, not a default placeholder)."
        )

    # Guarantee secure session cookie attributes behind Render HTTPS edge proxy
    app.config["SESSION_COOKIE_SECURE"] = True
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config.setdefault("SESSION_COOKIE_SAMESITE", "Lax")


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    _validate_production_app_config(app)

    # Apply ProxyFix behind Render TLS edge proxy (1 trusted hop for client IP & HTTPS scheme)
    if app.config.get("APP_ENV") == "production" or app.config.get("ENABLE_PROXY_FIX"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    # Initialize upload directories
    os.makedirs(app.config["PHOTO_FOLDER"], exist_ok=True)
    os.makedirs(app.config["RESUME_FOLDER"], exist_ok=True)

    # Database teardown
    app.teardown_appcontext(close_db)

    # CSRF Check before mutating requests
    @app.before_request
    def handle_csrf():
        # Exclude static assets
        if request.path.startswith("/static"):
            return
        check_csrf()

    # HTTP security headers
    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        if app.config.get("APP_ENV") == "production" and request.is_secure:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response

    # Global Context Processors
    @app.context_processor
    def inject_globals():
        return {
            "csrf_token": get_csrf_token,
            "is_admin_logged_in": is_admin_logged_in,
            "current_admin": get_current_admin,
            "is_candidate_logged_in": is_candidate_logged_in,
            "current_candidate": get_current_candidate,
        }

    # Register Blueprints
    app.register_blueprint(candidate_auth_bp)
    app.register_blueprint(candidate_bp)
    app.register_blueprint(applications_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(documents_bp)

    # Lightweight Health & Keep-Alive Endpoint
    @app.route("/health", methods=["GET", "HEAD"])
    def health_check():
        resp = jsonify({"status": "ok", "service": "vamsa-job-portal"})
        resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        return resp, 200

    # Error Handlers
    @app.errorhandler(400)
    def bad_request_error(e):
        if request.is_json:
            return jsonify({"error": str(e.description or "Bad request")}), 400
        return render_template("errors/400.html", error=e.description), 400

    @app.errorhandler(403)
    def forbidden_error(e):
        if request.is_json:
            return jsonify({"error": str(e.description or "Forbidden")}), 403
        return render_template("errors/403.html", error=e.description), 403

    @app.errorhandler(404)
    def not_found_error(e):
        if request.is_json:
            return jsonify({"error": "Resource not found"}), 404
        return render_template("errors/404.html", error=e.description), 404

    @app.errorhandler(413)
    def request_entity_too_large(e):
        msg = "Uploaded file exceeds the maximum allowed request size."
        if request.is_json:
            return jsonify({"error": msg}), 413
        return render_template("errors/400.html", error=msg), 413

    @app.errorhandler(500)
    def internal_server_error(e):
        if request.is_json:
            return jsonify({"error": "An internal server error occurred"}), 500
        return render_template("errors/500.html"), 500

    # Validate storage configuration and ensure DB schema is present
    with app.app_context():
        validate_supabase_storage_config()
        if not app.config.get("SKIP_DB_INIT_ON_STARTUP"):
            init_db()

    return app

app = create_app()

if __name__ == "__main__":
    is_prod = os.environ.get("APP_ENV") == "production"
    app.run(
        host="0.0.0.0" if is_prod else "127.0.0.1",
        port=int(os.environ.get("PORT", 5000)),
        debug=not is_prod,
    )
