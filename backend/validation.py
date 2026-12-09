import re
from datetime import datetime, date

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
PHONE_REGEX = re.compile(r"^\+?[\d\s\-()]{10,20}$")
PIN_REGEX = re.compile(r"^[A-Za-z0-9 \-]{3,12}$")

VALID_GENDERS = {"Male", "Female", "Other", "Prefer not to say"}
VALID_QUALIFICATIONS = {
    "10th",
    "12th / Intermediate",
    "ITI",
    "Diploma",
    "Bachelor's Degree",
    "Master's Degree",
    "Doctorate",
    "Other"
}
VALID_CANDIDATE_TYPES = {"Fresher", "Experienced"}

def calculate_age(dob_str):
    """Calculate integer age from YYYY-MM-DD date string."""
    try:
        dob = datetime.strptime(dob_str.strip(), "%Y-%m-%d").date()
        today = date.today()
        if dob > today:
            return None
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        return age
    except Exception:
        return None

def validate_phone(number_str):
    """Validate telephone number: 10 to 15 digits."""
    if not number_str:
        return False
    v = number_str.strip()
    digits = re.sub(r"\D", "", v)
    return bool(PHONE_REGEX.match(v) and 10 <= len(digits) <= 15)

def validate_application_form(form_data):
    """
    Validate all fields of the Job Application Form.
    Returns (cleaned_dict, error_dict).
    """
    errors = {}
    cleaned = {}

    # Spam bot honeypot check
    if form_data.get("website", "").strip():
        errors["general"] = "Spam bot submission detected."
        return cleaned, errors

    # --- Section 1: Personal Details ---
    full_name = form_data.get("full_name", "").strip()
    if not full_name:
        errors["full_name"] = "Full name is mandatory."
    elif len(full_name) > 100:
        errors["full_name"] = "Full name must be under 100 characters."
    cleaned["full_name"] = full_name

    dob = form_data.get("dob", "").strip()
    if not dob:
        errors["dob"] = "Date of birth is mandatory."
    else:
        age = calculate_age(dob)
        if age is None:
            errors["dob"] = "Date of birth cannot be in the future or invalid."
        elif age < 18 or age > 80:
            errors["dob"] = f"Applicants must be between 18 and 80 years old (calculated age: {age})."
        else:
            cleaned["dob"] = dob
            cleaned["age"] = age

    gender = form_data.get("gender", "").strip()
    if gender not in VALID_GENDERS:
        errors["gender"] = "Please select a valid gender option."
    cleaned["gender"] = gender

    # --- Section 2: Contact Details ---
    email = form_data.get("email", "").strip().lower()
    if not email or not EMAIL_REGEX.match(email):
        errors["email"] = "A valid email address is mandatory."
    cleaned["email"] = email

    mobile = form_data.get("mobile", "").strip()
    if not validate_phone(mobile):
        errors["mobile"] = "Enter a valid mobile number with 10 to 15 digits."
    cleaned["mobile"] = mobile

    alt_mobile = form_data.get("alternate_mobile", "").strip()
    if alt_mobile:
        if not validate_phone(alt_mobile):
            errors["alternate_mobile"] = "Alternate number must have 10 to 15 digits if provided."
        else:
            cleaned["alternate_mobile"] = alt_mobile
    else:
        cleaned["alternate_mobile"] = ""

    # --- Section 3: Address Details ---
    address1 = form_data.get("address_line1", "").strip()
    if not address1:
        errors["address_line1"] = "Address Line 1 is mandatory."
    elif len(address1) > 250:
        errors["address_line1"] = "Address Line 1 must be under 250 characters."
    cleaned["address_line1"] = address1

    cleaned["address_line2"] = form_data.get("address_line2", "").strip()

    city = form_data.get("city", "").strip()
    if not city:
        errors["city"] = "City is mandatory."
    cleaned["city"] = city

    state = form_data.get("state", "").strip()
    if not state:
        errors["state"] = "State is mandatory."
    cleaned["state"] = state

    pin = form_data.get("pin", "").strip()
    if not pin or not PIN_REGEX.match(pin):
        errors["pin"] = "Enter a valid PIN or postal code (3 to 12 alphanumeric characters)."
    cleaned["pin"] = pin

    country = form_data.get("country", "").strip() or "India"
    cleaned["country"] = country

    # --- Section 4: Educational Qualification ---
    qualification = form_data.get("qualification", "").strip()
    if qualification not in VALID_QUALIFICATIONS:
        errors["qualification"] = "Please select your highest qualification."
    cleaned["qualification"] = qualification

    other_qual = form_data.get("other_qualification", "").strip()
    if qualification == "Other":
        if not other_qual:
            errors["other_qualification"] = "Please specify your qualification."
        cleaned["other_qualification"] = other_qual
    else:
        cleaned["other_qualification"] = ""

    cleaned["course"] = form_data.get("course", "").strip()

    institution = form_data.get("institution", "").strip()
    if not institution:
        errors["institution"] = "School / College / University name is mandatory."
    cleaned["institution"] = institution

    passing_year = form_data.get("passing_year", "").strip()
    if not passing_year:
        errors["passing_year"] = "Year of passing is mandatory."
    else:
        try:
            py = int(passing_year)
            if 1960 <= py <= 2035:
                cleaned["passing_year"] = py
            else:
                errors["passing_year"] = "Passing year must be between 1960 and 2035."
        except ValueError:
            errors["passing_year"] = "Enter a valid 4-digit passing year."

    cleaned["percentage_cgpa"] = form_data.get("percentage_cgpa", "").strip()

    # --- Section 5: Experience and Skills ---
    candidate_type = form_data.get("candidate_type", "").strip()
    if candidate_type not in VALID_CANDIDATE_TYPES:
        errors["candidate_type"] = "Please select whether you are a Fresher or Experienced."
    cleaned["candidate_type"] = candidate_type

    if candidate_type == "Experienced":
        exp_years_val = form_data.get("experience_years", "").strip()
        if not exp_years_val:
            errors["experience_years"] = "Total experience years is mandatory for experienced candidates."
        else:
            try:
                ey = float(exp_years_val)
                if ey < 0 or ey > 65:
                    errors["experience_years"] = "Experience years must be between 0 and 65."
                elif cleaned.get("age") and ey > (cleaned["age"] - 14):
                    errors["experience_years"] = "Years of experience is too high for your age."
                else:
                    cleaned["experience_years"] = ey
            except ValueError:
                errors["experience_years"] = "Enter a valid number for experience years."

        exp_months_val = form_data.get("experience_months", "").strip()
        if not exp_months_val:
            cleaned["experience_months"] = 0
        else:
            try:
                em = int(exp_months_val)
                if 0 <= em <= 11:
                    cleaned["experience_months"] = em
                else:
                    errors["experience_months"] = "Experience months must be between 0 and 11."
            except ValueError:
                errors["experience_months"] = "Enter a valid number for experience months."

        company = form_data.get("company_name", "").strip()
        if not company:
            errors["company_name"] = "Current / Last company name is mandatory."
        cleaned["company_name"] = company

        title = form_data.get("job_title", "").strip()
        if not title:
            errors["job_title"] = "Current / Last job title is mandatory."
        cleaned["job_title"] = title

        cleaned["notice_period"] = form_data.get("notice_period", "").strip()
    else:
        # If Fresher, do not require or save experience values
        cleaned["experience_years"] = 0.0
        cleaned["experience_months"] = 0
        cleaned["company_name"] = ""
        cleaned["job_title"] = ""
        cleaned["notice_period"] = ""

    skills = form_data.get("skills", "").strip()
    if not skills:
        errors["skills"] = "Please enter at least one skill."
    elif len(skills) > 1000:
        errors["skills"] = "Skills description must be under 1000 characters."
    cleaned["skills"] = skills

    # --- Section 7: Consent ---
    consent = form_data.get("consent")
    if not (consent is True or consent == "on" or consent == "1" or consent == "true"):
        errors["consent"] = "You must confirm that the information is correct and agree to recruitment terms."
    cleaned["consent"] = 1

    return cleaned, errors


# ----------------- Candidate Authentication Validation -----------------

def validate_candidate_registration(form_data):
    """
    Validate candidate sign up fields.
    Returns (cleaned_dict, error_dict).
    """
    errors = {}
    cleaned = {}

    full_name = form_data.get("full_name", "").strip()
    if not full_name:
        errors["full_name"] = "Full name is mandatory."
    elif len(full_name) > 100:
        errors["full_name"] = "Full name must be under 100 characters."
    cleaned["full_name"] = full_name

    mobile = form_data.get("mobile", "").strip()
    if not mobile:
        errors["mobile"] = "Mobile number is mandatory."
    elif not validate_phone(mobile):
        errors["mobile"] = "Enter a valid 10 to 15 digit mobile number."
    cleaned["mobile"] = mobile

    email = form_data.get("email", "").strip().lower()
    if email:
        if not EMAIL_REGEX.match(email):
            errors["email"] = "Please enter a valid email address."
        else:
            cleaned["email"] = email
    else:
        cleaned["email"] = ""

    password = form_data.get("password", "")
    confirm_password = form_data.get("confirm_password", "")

    if not password:
        errors["password"] = "Password is mandatory."
    elif len(password) < 6:
        errors["password"] = "Password must be at least 6 characters long."

    if not confirm_password:
        errors["confirm_password"] = "Please confirm your password."
    elif password and password != confirm_password:
        errors["confirm_password"] = "Passwords do not match."

    cleaned["password"] = password
    return cleaned, errors


def validate_candidate_login(form_data):
    """
    Validate candidate login credentials.
    Returns (cleaned_dict, error_dict).
    """
    errors = {}
    cleaned = {}

    mobile = form_data.get("mobile", "").strip()
    if not mobile:
        errors["mobile"] = "Mobile number is mandatory."
    cleaned["mobile"] = mobile

    password = form_data.get("password", "")
    if not password:
        errors["password"] = "Password is mandatory."
    cleaned["password"] = password

    return cleaned, errors


def validate_profile_update(form_data):
    """Validate candidate profile edit fields."""
    errors = {}
    cleaned = {}

    full_name = form_data.get("full_name", "").strip()
    if not full_name:
        errors["full_name"] = "Full name is mandatory."
    elif len(full_name) > 100:
        errors["full_name"] = "Full name must be under 100 characters."
    cleaned["full_name"] = full_name

    email = form_data.get("email", "").strip().lower()
    if email:
        if not EMAIL_REGEX.match(email):
            errors["email"] = "Please enter a valid email address."
        else:
            cleaned["email"] = email
    else:
        cleaned["email"] = ""

    return cleaned, errors


def validate_password_change(form_data):
    """Validate candidate password change form."""
    errors = {}
    cleaned = {}

    current_password = form_data.get("current_password", "")
    new_password = form_data.get("new_password", "")
    confirm_password = form_data.get("confirm_password", "")

    if not current_password:
        errors["current_password"] = "Current password is required."

    if not new_password:
        errors["new_password"] = "New password is required."
    elif len(new_password) < 6:
        errors["new_password"] = "New password must be at least 6 characters long."

    if not confirm_password:
        errors["confirm_password"] = "Please confirm your new password."
    elif new_password and new_password != confirm_password:
        errors["confirm_password"] = "New passwords do not match."

    cleaned["current_password"] = current_password
    cleaned["new_password"] = new_password
    return cleaned, errors
