-- ======================================================================
-- VAMSA Job Application Portal — Supabase PostgreSQL Schema
-- Compatible with PostgreSQL 13+ / Supabase
-- ======================================================================

-- 1. Administrators Table
CREATE TABLE IF NOT EXISTS admins (
    id SERIAL PRIMARY KEY,
    username VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP WITH TIME ZONE
);

-- 2. Candidates Table (Registered Accounts)
CREATE TABLE IF NOT EXISTS candidates (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    mobile VARCHAR(20) UNIQUE NOT NULL,
    email VARCHAR(150) DEFAULT '',
    password_hash VARCHAR(255) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'Active',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_candidates_mobile ON candidates(mobile);

-- 3. Applications Table
CREATE TABLE IF NOT EXISTS applications (
    id SERIAL PRIMARY KEY,
    application_id VARCHAR(50) UNIQUE NOT NULL,
    candidate_id INTEGER REFERENCES candidates(id) ON DELETE SET NULL,
    full_name VARCHAR(150) NOT NULL,
    dob VARCHAR(20) NOT NULL,
    age INTEGER NOT NULL,
    gender VARCHAR(20) NOT NULL,
    email VARCHAR(150) NOT NULL,
    mobile VARCHAR(20) NOT NULL,
    alternate_mobile VARCHAR(20),
    address_line1 TEXT NOT NULL,
    address_line2 TEXT,
    city VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL,
    pin VARCHAR(20) NOT NULL,
    country VARCHAR(100) NOT NULL DEFAULT 'India',
    qualification VARCHAR(100) NOT NULL,
    other_qualification VARCHAR(150),
    course VARCHAR(150),
    institution VARCHAR(200) NOT NULL,
    passing_year INTEGER NOT NULL,
    percentage_cgpa VARCHAR(50),
    candidate_type VARCHAR(50) NOT NULL,
    experience_years REAL DEFAULT 0,
    experience_months INTEGER DEFAULT 0,
    company_name VARCHAR(200),
    job_title VARCHAR(150),
    notice_period VARCHAR(50),
    skills TEXT NOT NULL,
    photo_original_name VARCHAR(255) NOT NULL,
    photo_stored_name VARCHAR(255) NOT NULL,
    photo_path TEXT NOT NULL,
    photo_mime_type VARCHAR(100) NOT NULL,
    photo_size INTEGER NOT NULL,
    resume_original_name VARCHAR(255) NOT NULL,
    resume_stored_name VARCHAR(255) NOT NULL,
    resume_path TEXT NOT NULL,
    resume_mime_type VARCHAR(100) NOT NULL,
    resume_size INTEGER NOT NULL,
    consent INTEGER NOT NULL DEFAULT 1,
    application_status VARCHAR(50) NOT NULL DEFAULT 'New',
    admin_remarks TEXT DEFAULT '',
    reopened_for_editing INTEGER DEFAULT 0,
    submitted_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_apps_code ON applications(application_id);
CREATE INDEX IF NOT EXISTS idx_apps_status ON applications(application_status);
CREATE INDEX IF NOT EXISTS idx_apps_email ON applications(email);
CREATE INDEX IF NOT EXISTS idx_apps_mobile ON applications(mobile);
CREATE INDEX IF NOT EXISTS idx_apps_candidate_id ON applications(candidate_id);
CREATE INDEX IF NOT EXISTS idx_apps_submitted ON applications(submitted_at);

-- 4. Application Status History (Recruitment Evaluation Milestones)
CREATE TABLE IF NOT EXISTS application_status_history (
    id SERIAL PRIMARY KEY,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    previous_status VARCHAR(50) NOT NULL,
    new_status VARCHAR(50) NOT NULL,
    admin_id INTEGER REFERENCES admins(id) ON DELETE SET NULL,
    remarks TEXT DEFAULT '',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_history_app_id ON application_status_history(application_id);

-- 5. Password Reset OTPs
CREATE TABLE IF NOT EXISTS password_reset_otps (
    id SERIAL PRIMARY KEY,
    mobile VARCHAR(20) NOT NULL,
    otp_hash VARCHAR(255) NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    attempts INTEGER DEFAULT 0,
    used INTEGER DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_otps_mobile ON password_reset_otps(mobile);

-- 6. Permanent Application Deletion Audit Log (Independent Audit Trail)
CREATE TABLE IF NOT EXISTS application_deletion_audit (
    id SERIAL PRIMARY KEY,
    application_id VARCHAR(50) NOT NULL,
    admin_id INTEGER,
    admin_username VARCHAR(100),
    applicant_name VARCHAR(150),
    reason TEXT DEFAULT 'Permanent administrator deletion',
    deleted_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_audit_app_id ON application_deletion_audit(application_id);
CREATE INDEX IF NOT EXISTS idx_audit_deleted_at ON application_deletion_audit(deleted_at);


