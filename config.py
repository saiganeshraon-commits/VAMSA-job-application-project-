import os
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# Load environment variables from .env if present
load_dotenv(BASE_DIR / ".env")

APP_ENV = os.environ.get("APP_ENV", "development").lower()

def _resolve_secret_key(app_env=None):
    env = (app_env or os.environ.get("APP_ENV", "development")).lower()
    key = os.environ.get("SECRET_KEY")
    if not key or key.strip() in ("", "YOUR_SECRET_KEY"):
        if env == "production":
            raise ValueError(
                "CRITICAL SECURITY CONFIGURATION ERROR: SECRET_KEY must be set in production mode. "
                "Generate a cryptographically secure key and set it in your environment or .env file."
            )
        return "vamsa_dev_secret_key_change_in_production"
    return key.strip()

class Config:
    APP_ENV = APP_ENV
    SECRET_KEY = _resolve_secret_key()
    DATABASE_URL = os.environ.get("DATABASE_URL")
    DATABASE_PATH = os.environ.get("DATABASE_PATH") or str(BASE_DIR / "database" / "jobly.db")
    
    # Supabase Credentials
    SUPABASE_URL = os.environ.get("SUPABASE_URL")
    SUPABASE_PUBLISHABLE_KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY")
    SUPABASE_SECRET_KEY = os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    SUPABASE_RESUME_BUCKET = os.environ.get("SUPABASE_RESUME_BUCKET") or "resumes"
    SUPABASE_PHOTO_BUCKET = os.environ.get("SUPABASE_PHOTO_BUCKET") or "photos"

    # Upload Directories (local fallback / staging)
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or str(BASE_DIR / "uploads")
    PHOTO_FOLDER = str(Path(UPLOAD_FOLDER) / "photos")
    RESUME_FOLDER = str(Path(UPLOAD_FOLDER) / "resumes")
    
    # Upload Limits (in bytes) — optimized for 1,000+ candidates within 1 GB free tier
    MAX_PHOTO_SIZE = 500 * 1024           # 500 KB
    MAX_RESUME_SIZE = 2 * 1024 * 1024     # 2 MB
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB request limit

    # Allowed Extensions
    ALLOWED_PHOTO_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
    ALLOWED_RESUME_EXTENSIONS = {"pdf", "doc", "docx", "txt", "rtf"}
    
    # Session Configuration
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = (APP_ENV == "production")
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
    
    # Administrator Provisioning (Credentials read strictly from environment)
    ADMIN_DEFAULT_USERNAME = os.environ.get("ADMIN_DEFAULT_USERNAME")
    ADMIN_DEFAULT_PASSWORD = os.environ.get("ADMIN_DEFAULT_PASSWORD")

class TestConfig(Config):
    TESTING = True
    APP_ENV = "testing"
    SECRET_KEY = "vamsa_testing_secret_key_fixed"
    DATABASE_URL = None  # Force SQLite in automated tests so tests run offline
    DATABASE_PATH = str(BASE_DIR / "database" / "jobly_test.db")
    SUPABASE_URL = None
    SUPABASE_SECRET_KEY = None
    SUPABASE_SERVICE_ROLE_KEY = None
    SUPABASE_PUBLISHABLE_KEY = None
    ADMIN_DEFAULT_USERNAME = "vamsa"
    ADMIN_DEFAULT_PASSWORD = "vamsa@1234"
    WTF_CSRF_ENABLED = False
