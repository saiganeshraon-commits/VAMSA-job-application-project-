import os
import re
import secrets
import logging
import urllib.request
import urllib.error
import json
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
from backend.database import get_db

logger = logging.getLogger("whatsapp_otp")
logger.setLevel(logging.INFO)

OTP_EXPIRY_MINUTES = 5
MAX_OTP_ATTEMPTS = 5

def generate_otp():
    """Generate a cryptographically secure 6-digit numerical OTP."""
    return f"{secrets.randbelow(900000) + 100000:06d}"

def format_otp_message(otp):
    """Format the mandatory WhatsApp OTP message template."""
    return (
        "Hello!\n\n"
        "Your OTP for resetting your Job Application Portal password is:\n\n"
        f"{otp}\n\n"
        "This OTP is valid for 5 minutes.\n\n"
        "Please do not share this OTP with anyone.\n\n"
        "Thank you!"
    )

def send_whatsapp_message(mobile, message_text):
    """
    Send a WhatsApp message using Cloud API or fallback to development mode.
    Returns (success: bool, info_message: str, is_dev_mode: bool)
    """
    token = os.environ.get("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_number_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    api_url = os.environ.get("WHATSAPP_API_URL", "").strip()

    if not api_url and phone_number_id:
        api_url = f"https://graph.facebook.com/v19.0/{phone_number_id}/messages"

    # Normalize phone: extract only digits
    digits = re.sub(r"\D", "", mobile)
    # Default to 91 prefix if 10 digits
    if len(digits) == 10:
        recipient = f"91{digits}"
    else:
        recipient = digits

    if not token or not api_url:
        logger.info(f"[DEV MODE] WhatsApp message to +{recipient}:\n{message_text}")
        return True, "Development mode: WhatsApp API not configured. OTP logged locally.", True

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient,
        "type": "text",
        "text": {"preview_url": False, "body": message_text}
    }

    try:
        req = urllib.request.Request(
            api_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            },
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            if response.status in (200, 201):
                logger.info(f"WhatsApp OTP sent successfully to +{recipient}")
                return True, "OTP dispatched via WhatsApp.", False
            else:
                return False, f"WhatsApp API responded with status {response.status}", False
    except Exception as e:
        logger.warning(f"WhatsApp API delivery failed: {e}. Falling back to dev mode.")
        return True, f"Delivery notice: {str(e)}", True


def create_and_dispatch_otp(mobile):
    """
    Generate OTP, store hashed OTP in SQLite, and dispatch via WhatsApp.
    Returns dict with status, dev_otp (if in dev mode), and message.
    """
    db = get_db()
    otp = generate_otp()
    otp_hash = generate_password_hash(otp)
    now = datetime.now()
    expires_at = now + timedelta(minutes=OTP_EXPIRY_MINUTES)

    # Invalidate previous unused OTPs for this mobile
    db.execute(
        "UPDATE password_reset_otps SET used = 1 WHERE mobile = ? AND used = 0",
        (mobile,)
    )

    db.execute("""
        INSERT INTO password_reset_otps (mobile, otp_hash, expires_at, attempts, used, created_at)
        VALUES (?, ?, ?, 0, 0, ?)
    """, (mobile, otp_hash, expires_at, now))
    db.commit()

    message = format_otp_message(otp)
    success, info, is_dev = send_whatsapp_message(mobile, message)

    return {
        "success": success,
        "is_dev": is_dev,
        "dev_otp": otp if is_dev else None,
        "info": info
    }


def verify_otp_submission(mobile, submitted_otp):
    """
    Verify submitted numerical OTP against active unexpired hash in SQLite.
    Returns (is_valid: bool, error_message: str)
    """
    db = get_db()
    now = datetime.now()

    record = db.execute("""
        SELECT * FROM password_reset_otps
        WHERE mobile = ? AND used = 0
        ORDER BY created_at DESC
        LIMIT 1
    """, (mobile,)).fetchone()

    if not record:
        return False, "No active OTP request found. Please request a new OTP."

    if record["attempts"] >= MAX_OTP_ATTEMPTS:
        db.execute("UPDATE password_reset_otps SET used = 1 WHERE id = ?", (record["id"],))
        db.commit()
        return False, "Maximum attempts exceeded. Please request a new OTP."

    # Check expiry
    expires_at = record["expires_at"]
    if isinstance(expires_at, str):
        try:
            expires_at = datetime.fromisoformat(expires_at)
        except Exception:
            pass

    if expires_at and now > expires_at:
        db.execute("UPDATE password_reset_otps SET used = 1 WHERE id = ?", (record["id"],))
        db.commit()
        return False, "OTP has expired. Please request a new OTP."

    # Validate OTP
    if check_password_hash(record["otp_hash"], submitted_otp.strip()):
        db.execute("UPDATE password_reset_otps SET used = 1 WHERE id = ?", (record["id"],))
        db.commit()
        return True, ""
    else:
        new_attempts = record["attempts"] + 1
        db.execute("UPDATE password_reset_otps SET attempts = ? WHERE id = ?", (new_attempts, record["id"]))
        db.commit()
        remaining = MAX_OTP_ATTEMPTS - new_attempts
        return False, f"Invalid OTP. {remaining} attempt(s) remaining."
