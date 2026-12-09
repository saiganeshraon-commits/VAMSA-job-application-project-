import os
import re
import mimetypes
from flask import current_app

_supabase_clients = {}

_PLACEHOLDERS = (
    "your_supabase",
    "YOUR_",
    "[YOUR-",
    "<YOUR-",
)


def is_production_mode():
    """Return True when the application is running in production mode."""
    if current_app:
        env = current_app.config.get("APP_ENV") or os.environ.get("APP_ENV", "development")
        return str(env).lower() == "production" and not current_app.config.get("TESTING", False)
    return os.environ.get("APP_ENV", "development").lower() == "production"


def _is_valid_config_value(val, allow_publishable=True):
    """Validate that a credential/URL string is non-empty and not a template placeholder."""
    if not val or not isinstance(val, str):
        return False
    stripped = val.strip()
    if not stripped:
        return False
    for ph in _PLACEHOLDERS:
        if ph in stripped:
            return False
    if not allow_publishable and stripped.startswith("sb_publishable_"):
        return False
    return True


def _resolve_storage_credentials():
    """
    Resolve Supabase URL and privileged server secret key strictly from
    SUPABASE_SECRET_KEY or SUPABASE_SERVICE_ROLE_KEY (never publishable/anon keys).
    """
    if current_app:
        is_testing = bool(current_app.config.get("TESTING", False))
        # Honor explicit config keys (including None in TestConfig) without leaking .env
        url = (
            current_app.config.get("SUPABASE_URL")
            if "SUPABASE_URL" in current_app.config
            else (None if is_testing else os.environ.get("SUPABASE_URL"))
        )
        if "SUPABASE_SECRET_KEY" in current_app.config or "SUPABASE_SERVICE_ROLE_KEY" in current_app.config:
            secret_key = (
                current_app.config.get("SUPABASE_SECRET_KEY")
                or current_app.config.get("SUPABASE_SERVICE_ROLE_KEY")
            )
        elif is_testing:
            secret_key = None
        else:
            secret_key = (
                os.environ.get("SUPABASE_SECRET_KEY")
                or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
            )
    else:
        url = os.environ.get("SUPABASE_URL")
        secret_key = (
            os.environ.get("SUPABASE_SECRET_KEY")
            or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        )

    return (
        url.strip() if isinstance(url, str) else url,
        secret_key.strip() if isinstance(secret_key, str) else secret_key,
    )


def validate_supabase_storage_config():
    """
    Verify required Supabase Storage configuration in production mode.
    Raises RuntimeError if URL or server secret key is missing, placeholder, or publishable.
    """
    if not is_production_mode():
        return True

    url, secret_key = _resolve_storage_credentials()
    if not _is_valid_config_value(url) or not str(url).startswith(("http://", "https://")):
        raise RuntimeError(
            "CRITICAL CONFIGURATION ERROR: Valid SUPABASE_URL is mandatory in production mode."
        )
    if not _is_valid_config_value(secret_key, allow_publishable=False):
        raise RuntimeError(
            "CRITICAL SECURITY CONFIGURATION ERROR: Server-side Supabase Storage requires "
            "SUPABASE_SECRET_KEY or SUPABASE_SERVICE_ROLE_KEY in production mode. "
            "Publishable/anon keys cannot be used."
        )
    return True


def _extract_bucket_and_object(bucket_type, file_path_or_uri, stored_name=None):
    """
    Extract target bucket and object key from a canonical 'supabase://bucket/object' URI,
    stored_name metadata, or legacy Windows/POSIX local path.
    """
    bucket = get_bucket_name(bucket_type)
    if file_path_or_uri and isinstance(file_path_or_uri, str) and file_path_or_uri.startswith("supabase://"):
        parts = file_path_or_uri.replace("supabase://", "", 1).split("/", 1)
        if len(parts) == 2 and parts[0] and parts[1]:
            return parts[0], parts[1]

    # Prefer explicit stored_name metadata for legacy non-URI records
    if stored_name and isinstance(stored_name, str) and stored_name.strip():
        clean_stored = re.split(r"[/\\]", stored_name.strip())[-1]
        if clean_stored:
            return bucket, clean_stored

    if not file_path_or_uri:
        return bucket, ""

    clean_filename = re.split(r"[/\\]", str(file_path_or_uri))[-1]
    return bucket, clean_filename


def get_supabase_client():
    """
    Get or initialize a Supabase Python client using privileged server credentials
    (SUPABASE_SECRET_KEY or SUPABASE_SERVICE_ROLE_KEY).
    Never falls back to publishable or anon keys.
    """
    url, key = _resolve_storage_credentials()

    if not _is_valid_config_value(url) or not _is_valid_config_value(key, allow_publishable=False):
        if is_production_mode():
            validate_supabase_storage_config()
        return None

    cache_key = (url, key)
    if cache_key in _supabase_clients:
        return _supabase_clients[cache_key]

    try:
        from supabase import create_client
        client = create_client(url, key)
        _supabase_clients[cache_key] = client
        return client
    except Exception as e:
        if current_app:
            current_app.logger.warning(f"Could not initialize Supabase client: {type(e).__name__}")
        if is_production_mode():
            raise RuntimeError(f"Failed to initialize Supabase Storage client in production: {type(e).__name__}")
        return None


def is_supabase_storage_enabled():
    """Return True if privileged Supabase Storage credentials are configured."""
    url, key = _resolve_storage_credentials()
    return _is_valid_config_value(url) and _is_valid_config_value(key, allow_publishable=False)


def get_bucket_name(bucket_type):
    """Normalize bucket type to standard VAMSA bucket names ('photos' or 'resumes')."""
    b = str(bucket_type).lower()
    if "photo" in b:
        if current_app and current_app.config.get("SUPABASE_PHOTO_BUCKET"):
            return current_app.config["SUPABASE_PHOTO_BUCKET"]
        return os.environ.get("SUPABASE_PHOTO_BUCKET") or "photos"
    if current_app and current_app.config.get("SUPABASE_RESUME_BUCKET"):
        return current_app.config["SUPABASE_RESUME_BUCKET"]
    return os.environ.get("SUPABASE_RESUME_BUCKET") or "resumes"


def ensure_bucket_exists(client, bucket_name):
    """Ensure that the target private Supabase Storage bucket exists."""
    try:
        buckets = client.storage.list_buckets()
        if buckets:
            existing = [b.name for b in buckets] if hasattr(buckets[0], "name") else [b["name"] for b in buckets]
        else:
            existing = []
        if bucket_name not in existing:
            client.storage.create_bucket(bucket_name, options={"public": False})
    except Exception:
        # Ignore if bucket already exists or permissions restrict listing
        pass


def upload_document_to_supabase(bucket_type, file_bytes, filename, content_type=None, raise_on_error=None):
    """
    Upload a document (photo or resume) directly to private Supabase Storage.
    Raises RuntimeError if upload fails in production (or when raise_on_error=True).
    """
    should_raise = is_production_mode() if raise_on_error is None else bool(raise_on_error)
    client = get_supabase_client()
    if not client:
        if should_raise:
            raise RuntimeError("Supabase Storage client is not configured with a valid server secret key.")
        return None

    bucket = get_bucket_name(bucket_type)
    ensure_bucket_exists(client, bucket)

    if not content_type:
        content_type, _ = mimetypes.guess_type(filename)
        content_type = content_type or "application/octet-stream"

    file_options = {
        "content-type": content_type,
        "upsert": "true",
    }

    try:
        client.storage.from_(bucket).upload(
            path=filename,
            file=file_bytes,
            file_options=file_options,
        )
        return {
            "success": True,
            "bucket": bucket,
            "path": filename,
            "storage_uri": f"supabase://{bucket}/{filename}",
        }
    except Exception as e:
        if current_app:
            current_app.logger.error(f"Supabase Storage upload failed for {bucket}/{filename}: {type(e).__name__}: {e}")
        if should_raise:
            raise RuntimeError(f"Document upload to Supabase Storage failed ({bucket}/{filename}).") from e
        return None


def delete_storage_file(bucket_type, file_path_or_uri, stored_name=None):
    """
    Safely delete a document from Supabase Storage.
    Supports canonical 'supabase://bucket/filename' URIs, stored_name metadata, or legacy paths.
    """
    if not file_path_or_uri and not stored_name:
        return False

    client = get_supabase_client()
    if not client:
        return False

    bucket, clean_filename = _extract_bucket_and_object(bucket_type, file_path_or_uri, stored_name=stored_name)
    if not clean_filename:
        return False

    try:
        client.storage.from_(bucket).remove([clean_filename])
        return True
    except Exception as e:
        if current_app:
            current_app.logger.warning(f"Supabase Storage deletion failed for {bucket}/{clean_filename}: {e}")
        return False


def get_temporary_document_url(bucket_type, file_path_or_uri, expires_in=600, download_name=None, stored_name=None):
    """
    Generate a temporary signed URL for secure, authenticated private bucket access.
    When download_name is supplied, sets Supabase attachment download filename options.
    """
    if not file_path_or_uri and not stored_name:
        return None

    client = get_supabase_client()
    if not client:
        return None

    bucket, clean_filename = _extract_bucket_and_object(bucket_type, file_path_or_uri, stored_name=stored_name)
    if not clean_filename:
        return None

    try:
        if download_name:
            res = client.storage.from_(bucket).create_signed_url(
                clean_filename,
                expires_in,
                options={"download": download_name},
            )
        else:
            res = client.storage.from_(bucket).create_signed_url(clean_filename, expires_in)
        if isinstance(res, dict) and "signedURL" in res:
            return res["signedURL"]
        if hasattr(res, "signed_url"):
            return res.signed_url
        if isinstance(res, str):
            return res
        return None
    except Exception as e:
        if current_app:
            current_app.logger.warning(f"Could not generate signed URL for {bucket}/{clean_filename}: {e}")
        return None
