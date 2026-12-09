# VAMSA Job Application Portal — Security Audit & Bug Inspection Report

**Audit Date:** December 3, 2026  
**Target Workspace:** `D:\Job Application`  
**Git HEAD Inspected:** `80c10ca` (`clean` working tree prior to creating this report)  
**Audit Mode:** Strictly Read-Only Inspection & Isolated Non-Destructive Testing (zero existing application files, schemas, environment settings, or database records were modified)

---

## 1. Executive Summary

A comprehensive, read-only security audit and code inspection was conducted across the **VAMSA Job Application Portal** (Python 3.13 / Flask 3.1.3 / Gunicorn 23.0.0 / PostgreSQL + SQLite dual backend / Supabase Private Storage / Render target). All application routes, authentication and session helpers, input validation rules, file upload/download handlers, SQL queries, HTML/Jinja2 templates, client-side JavaScript, deployment artifacts, scripts, and the automated test suite were reviewed and cross-referenced against all 30 items in *The Ultimate Vibe Coding Security Audit Guide*.

### Key Takeaways
- **Strengths Observed:** Parameterized SQL queries (`?` / `%s` placeholders) are used consistently across application routes; Jinja2 auto-escaping is active on HTML templates; CSRF protection (`hmac.compare_digest`) is enforced on browser form mutations via `@app.before_request`; uploaded files undergo extension allowlisting, dangerous extension blocking, size limits, UUID renaming, and magic-byte verification; private Supabase Storage buckets are configured with server-side secret keys only (`SUPABASE_SECRET_KEY` / `SUPABASE_SERVICE_ROLE_KEY`), 10-minute signed URLs (`600s`), and `Cache-Control: no-store` headers; production startup enforces non-default `SECRET_KEY`, `SESSION_COOKIE_SECURE=True`, `HttpOnly`, `SameSite=Lax`, masked exception messages, and single-hop `ProxyFix`.
- **Critical / High Risks Identified:**
  1. **Cross-Account Application & Document Takeover (IDOR / Broken Access Control — High):** Applications submitted anonymously on `/apply` or carrying a victim's mobile number can be claimed and read (including PII, photo, and PDF/DOCX resume) by any attacker registering with that unverified mobile number on `/register`, or via mobile-based matching in `check_document_access()`.
  2. **Suspended Account Bypass & Unlimited Brute Force on `/register` (High):** `POST /register` signs in existing accounts when mobile and password match **without checking `status != 'Active'`**, and fails to call `record_failed_login()` on wrong passwords (allowing unlimited password guessing and bypassing account suspension).
  3. **Unauthenticated PII Exposure on `/success/<app_code>` (High):** Application confirmation URLs (`APP-YYYY-XXXXXX`) display applicant full name, email, mobile, qualification, candidate type, and timestamp without session/token verification.
  4. **Stored / Reflected DOM-Based XSS Without CSP (`static/js/form.js` — High):** `renderSkills()` writes unescaped skill values into `tag.innerHTML`, executing scripts on page load in `/dashboard/application` (`my_application.html`) and validation re-renders on `/apply`, unmitigated because no `Content-Security-Policy` header is set.
- **Additional Medium/Low Risks & Operational Bugs:** Open redirects (`?next=...`) on both logins; CSV formula injection in `/admin/export/csv`; unhandled `AttributeError` 500 error on JSON array POST bodies in `check_csrf()`; missing PostgreSQL Row-Level Security (RLS) statements in `schema_postgres.sql`; volatile/lock-free in-memory rate limiting bypassable across IPs; dormant OTP service (`otp_bp` unregistered) leaking `dev_otp` if WhatsApp API fails and referencing missing templates; broken `log_admin_activity()` targeting a non-existent `admin_activity_logs` table; candidate dashboard crash (`TypeError` 500) / redirect loop if candidate DB row is deleted; local `.env` PostgreSQL authentication error (`FATAL: password authentication failed for user "postgres"`) crashing `import app`; and **1 failing test** (`73/74` passing) in `tests/test_production_readiness.py` due to `.gitignore` divergence.

---

## 2. Project Architecture Reviewed

| Layer | Reviewed Files | Purpose & Implementation Summary |
| :--- | :--- | :--- |
| **Application Bootstrap & Config** | `app.py`, `config.py`, `Procfile`, `render.yaml`, `.env.example`, `.gitignore`, `requirements.txt` | Flask app factory executed eagerly at module import (`app = create_app()`); `Config` & `TestConfig`; `ProxyFix(x_for=1, x_proto=1, x_host=1, x_prefix=1)` in production; `@app.before_request` global CSRF guard; `@app.after_request` security headers; Render Gunicorn command `--workers 1 --threads 4 --timeout 120`. |
| **Database & Schema** | `backend/database.py`, `schema_postgres.sql`, `scripts/*.py` | Dual backend adapter (`ThreadedConnectionPool(minconn=1, maxconn=5)` via `psycopg2` for Supabase PostgreSQL; `sqlite3` fallback in non-production). Tables: `admins`, `candidates`, `applications`, `application_status_history`, `password_reset_otps`, `application_deletion_audit`. |
| **Auth, Sessions & Validation** | `backend/auth.py`, `backend/validation.py` | Cookie-based Flask signed sessions (`12h` lifetime); `scrypt`/`werkzeug` password hashing; in-memory `LOGIN_ATTEMPTS` dict (`5` attempts / `600s`); regex & range validation for application, registration, login, and profile forms. |
| **Route Blueprints** | `backend/routes/applications.py`, `candidate_auth.py`, `candidate_dashboard.py`, `admin.py`, `documents.py`, `otp.py` (unregistered) | Public application submission (`/`, `/apply`, `/success/<app_code>`); candidate registration/login/logout (`/register`, `/login`, `/logout`); candidate portal (`/dashboard/*`); recruiter portal (`/admin/*`); authorized photo/resume proxy (`/documents/*`). Note: `otp_bp` (`/forgot-password`, `/verify-otp`, `/resend-otp`, `/reset-password`) is defined in `backend/routes/otp.py` + `backend/otp_service.py` but NOT registered in `app.py`. |
| **File Storage & Uploads** | `backend/upload_handler.py`, `backend/supabase_storage.py` | Extension blocklist/allowlist, size checks (`2 MB` photo / `10 MB` resume / `16 MB` max body), magic bytes verification, UUID naming, direct upload to private Supabase Storage buckets (`photos`, `resumes`), `600s` signed URLs with optional `download_name`. |
| **Frontend Templates & Assets** | `templates/**/*.html`, `static/js/*.js`, `static/css/*.css` | Server-rendered Jinja2 views; active application script `static/js/form.js`, admin analytics `static/js/admin.js` (bundled `chart.min.js`), plus unreferenced legacy scripts (`static/js/applicant.js`, `application.js`, `uploads.js`). |
| **Automated Test Suite** | `tests/test_*.py` (9 files, 74 test cases) | Unit and integration tests covering application submission, admin workflows, auth, candidate portal, OTP service, uploads, database security guards, and Render production readiness. |

---

## 3. Security Checks Performed (30-Item Checklist Mapping)

Every item from *The Ultimate Vibe Coding Security Audit Guide* was explicitly evaluated against the VAMSA portal codebase:

| No. | Guide Vulnerability Category | Applicability to VAMSA | Audit Status / Result |
| :-: | :--- | :--- | :--- |
| **1** | **Broken Access Control** | Applicable (Public vs Candidate vs Admin vs Document routes) | **Issues Found** (`VULN-02`, `VULN-03`, `VULN-01`) — admin routes enforce `@admin_required`, but suspended candidate checks fail on `/register` & active sessions, and `/success/<app_code>` has no access control. |
| **2** | **IDOR / BOLA** | Applicable (`app_id`, `app_code`, document endpoints) | **Issues Found** (`VULN-01`, `VULN-03`) — unverified mobile auto-linking & `check_document_access()` mobile matching expose another applicant's PII/photo/resume. |
| **3** | **Exposed API Keys** | Applicable (`.env`, `.env.example`, frontend JS, Git history) | **Partial / Info** (`VULN-12`) — Git history clean of `.env`/`*.db`; no private keys in frontend JS; `.env.example` exposes project ref & test defaults, and notes prior key regeneration. |
| **4** | **Price Manipulation** | Not Applicable (No commerce/pricing in portal) | Checked: N/A (Recruitment form & portal only; no monetary fields). |
| **5** | **Negative Quantity Exploit** | Low applicability (Experience/year numeric bounds) | **Passed (Boundary Checked)** — `experience_years` (`0..65`), `experience_months` (`0..11`), `passing_year` (`1960..2035`), `age` (`18..80`) enforced in `backend/validation.py`. |
| **6** | **Fake Payment** | Not Applicable (No payment gateway) | Checked: N/A (No payment processing exists). |
| **7** | **Coupon & Reward Abuse** | Not Applicable (No coupons/rewards) | Checked: N/A. |
| **8** | **Privilege Escalation** | Applicable (Candidate vs Admin roles, session flags) | **Passed** — `is_admin` and `is_candidate` flags are set strictly server-side (`session.clear()` before setting role), separated tables (`admins` vs `candidates`), no mass-assignment of roles. |
| **9** | **Authentication & OTP Bypass** | Applicable (`/login`, `/register`, `/admin/login`, `otp_service.py`) | **Issues Found** (`VULN-02`, `VULN-07`) — `/register` skips suspension & rate-limit recording; dormant OTP module leaks `dev_otp` on Graph API exception & skips rate-limit counter. |
| **10** | **Prompt Injection** | Not Applicable (No LLM/AI integration in runtime app) | Checked: N/A at runtime. |
| **11** | **Cross-Site Scripting (XSS)** | Applicable (Jinja2 templates, JS DOM, CSV export) | **Issues Found** (`VULN-04`) — Jinja2 templates auto-escape properly, but `static/js/form.js:379` has Stored/Reflected DOM XSS via `tag.innerHTML` on `skills`, and `CSP` header is missing. |
| **12** | **Malicious File Upload** | Applicable (Photo & Resume uploads, Document preview) | **Partial / Improvements** (`VULN-11`) — Strong magic bytes, UUID storage, private buckets, size caps; gaps include generic ZIP `PK\x03\x04` check for `.docx`, no PDF JS/macro sanitization or AV scan, inline PDF preview (`<iframe>`), fallback branch on empty signatures. |
| **13** | **Environment Variable Exposure** | Applicable (`.env`, `config.py`, error handlers, Git history) | **Partial / Info** (`VULN-12`, `BUG-01`) — `.env` is ignored by `.gitignore` and never committed; prod masks SQL/storage errors. Local `.env` DB auth fails on startup (`import app`). |
| **14** | **SQL / NoSQL Injection** | Applicable (SQLite + PostgreSQL raw SQL) | **Passed** — Verified every SQL statement in `backend/routes/*.py`, `backend/auth.py`, `backend/database.py`, and `backend/otp_service.py` uses parameterized `?`/`%s` bindings; search & sort use strict allowlist / parameters. |
| **15** | **JWT Vulnerabilities** | Not directly in Flask app (Flask cookie uses `itsdangerous`; Supabase client uses configured server key) | Checked: No custom JWT auth in app routes; Supabase server key validated against `sb_publishable_` misuse. |
| **16** | **Rate Limit Bypass & DoS** | Applicable (`LOGIN_ATTEMPTS`, `ProxyFix`, form sizes, Gunicorn worker threads) | **Issues Found** (`VULN-08`, `VULN-09`) — Unsynchronized in-memory rate limit dict lost on restart & bypassed via IP rotation; JSON list POST triggers 500 `AttributeError`; 150 KB+ passwords accepted into `scrypt`; unbounded text fields. |
| **17** | **Row-Level Security (RLS) Bypass** | Applicable (Supabase PostgreSQL `public` schema & Storage buckets) | **Potential Vulnerability** (`VULN-10`) — `schema_postgres.sql` creates all 6 tables in `public` with zero RLS policies; Supabase live dashboard RLS/PostgREST exposure could not be verified offline. |
| **18** | **Predictable Security Tokens** | Applicable (CSRF token, `application_id`, OTP, UUID filenames) | **Passed** — CSRF (`secrets.token_hex(32)`), OTP (`secrets.randbelow(900000)+100000`), reset token (`secrets.token_hex(16)`), `uuid.uuid4()` filenames and app IDs (`16^6` IDs have separate IDOR concern in `VULN-03`, not RNG weakness). |
| **19** | **Cross-Site Request Forgery (CSRF)** | Applicable (All POST routes across `/apply`, `/register`, `/login`, `/dashboard/*`, `/admin/*`) | **Passed (with minor DoS bug)** — `@app.before_request` validates CSRF token via `hmac.compare_digest`, `SameSite=Lax`, all forms checked carry hidden `csrf_token`. Exception: JSON array body triggers 500 (`VULN-08`). |
| **20** | **CORS Misconfiguration** | Applicable (Browser cross-origin exposure) | **Passed** — `flask-cors` is not enabled or configured; standard browser Same-Origin Policy applies cleanly. |
| **21** | **Server-Side Request Forgery (SSRF)** | Applicable (Supabase client & WhatsApp HTTP calls) | **Passed** — Server makes outbound HTTPS calls only to static env-configured `SUPABASE_URL` and Graph API (`WHATSAPP_API_URL` / `WHATSAPP_PHONE_NUMBER_ID`), never user-supplied URLs. |
| **22** | **Insecure Session Management** | Applicable (Flask cookie settings, session rotation, revocation) | **Partial** (`VULN-02`, `VULN-12`) — `session.clear()` on login/logout, `HttpOnly`, `SameSite=Lax`, `Secure` enforced in prod; lacks session revocation on suspension/password change and idle timeout (`12h` lifetime). |
| **23** | **OAuth / SSO Vulnerabilities** | Not Applicable (No OAuth/SSO implemented) | Checked: N/A. |
| **24** | **Prototype Pollution** | Applicable (Client-side JavaScript) | **Passed** — Reviewed `static/js/form.js`, `admin.js`, `applicant.js`, `application.js`, `uploads.js`; no unsafe deep object merge or user-keyed property assignment on `Object.prototype`. |
| **25** | **Regular Expression DoS (ReDoS)** | Applicable (`backend/validation.py` regexes) | **Passed** — `EMAIL_REGEX`, `PHONE_REGEX`, and `PIN_REGEX` do not contain nested catastrophic quantifiers; `EMAIL_REGEX` minor domain validation permissiveness noted in code quality. |
| **26** | **WebSocket Hijacking** | Not Applicable (No WebSockets) | Checked: N/A. |
| **27** | **Server-Side Template Injection (SSTI)** | Applicable (`render_template` in Flask) | **Passed** — All responses render static template files via `render_template()`, never `render_template_string()` with user input. |
| **28** | **Dependency Vulnerabilities** | Applicable (`requirements.txt`, Python packages) | **Not Fully Audited (`pip-audit`/`safety` absent)** — Verified `requirements.txt` pins `Flask==3.1.3`, `Werkzeug==3.1.6`, `supabase==2.34.1`, `psycopg2-binary==2.9.13`, `gunicorn==23.0.0`, `python-dotenv==1.1.0`; automated CVE scanner not installed (see Section 12). |
| **29** | **Mass Assignment** | Applicable (`request.form` -> SQL inserts/updates) | **Passed** — All `INSERT` and `UPDATE` statements explicitly extract named cleaned fields via `validation.py` and list columns explicitly; `candidate_id` and `application_status` cannot be injected via public forms. |
| **30** | **Security Misconfiguration** | Applicable (Production startup guards, headers, error pages, debug mode) | **Issues Found** (`VULN-04`, `VULN-05`, `VULN-06`, `BUG-01`) — Core startup guards & debug=False are good, but CSP is missing, open redirects exist on logins, CSV export lacks formula escaping, and eager `init_db()` at import breaks offline/bad-DB imports. |

---

## 4. Passed Security Checks

The following controls were inspected in source code and/or verified by tests and isolated PoCs and found to function properly:

1. **SQL Injection Prevention Across All Routes & Wrappers:**
   Every SQL execution in [backend/routes/admin.py](file:///d:/Job%20Application/backend/routes/admin.py), [backend/routes/applications.py](file:///d:/Job%20Application/backend/routes/applications.py), [backend/routes/candidate_auth.py](file:///d:/Job%20Application/backend/routes/candidate_auth.py), [backend/routes/candidate_dashboard.py](file:///d:/Job%20Application/backend/routes/candidate_dashboard.py), [backend/routes/documents.py](file:///d:/Job%20Application/backend/routes/documents.py), and [backend/auth.py](file:///d:/Job%20Application/backend/auth.py) uses parameterized bindings (`?` translated cleanly to `%s` by `PostgresCursorWrapper.execute` in [backend/database.py](file:///d:/Job%20Application/backend/database.py#L84-L114)). The `sort` parameter in `applications_list()` selects from a fixed `if/else` branch, not raw SQL interpolation.
2. **Global CSRF Enforcement (`hmac.compare_digest`):**
   `handle_csrf()` in [app.py](file:///d:/Job%20Application/app.py#L62-L67) calls `check_csrf()` ([backend/auth.py](file:///d:/Job%20Application/backend/auth.py#L26-L40)) on every non-static `POST`, `PUT`, `PATCH`, `DELETE` request, and all state-changing `<form>` elements observed in `templates/` embed `{{ csrf_token() }}`. Verified in PoC (`POC_CSRF_BLOCK: 400`).
3. **Production Secret Key & Secure Cookie Guards:**
   `_validate_production_app_config()` ([app.py](file:///d:/Job%20Application/app.py#L27-L42)) and `_resolve_secret_key()` ([config.py](file:///d:/Job%20Application/config.py#L13-L23)) reject missing, short (`< 16` chars), or placeholder `SECRET_KEY` values when `APP_ENV=production` and enforce `SESSION_COOKIE_SECURE=True`, `SESSION_COOKIE_HTTPONLY=True`, and `SESSION_COOKIE_SAMESITE="Lax"`. Both `login_admin()` and `login_candidate()` invoke `session.clear()` before setting identity keys, preventing session fixation.
4. **Fail-Fast Production Database & Storage Key Validation:**
   [backend/database.py](file:///d:/Job%20Application/backend/database.py#L285-L375) prohibits silent fallback to SQLite in production. [backend/supabase_storage.py](file:///d:/Job%20Application/backend/supabase_storage.py#L39-L96) requires `SUPABASE_SECRET_KEY` or `SUPABASE_SERVICE_ROLE_KEY`, explicitly blocking `sb_publishable_*` keys and template placeholders, and [backend/upload_handler.py](file:///d:/Job%20Application/backend/upload_handler.py#L159-L176) blocks local disk upload fallback in production.
5. **Private Storage Access Controls, Path Containment & No-Cache Headers:**
   [backend/routes/documents.py](file:///d:/Job%20Application/backend/routes/documents.py#L15-L76) verifies local path containment via `Path.resolve()` (`verify_path_containment()`), enforces `403` on unauthenticated or non-admin/non-owner document requests, uses `600s` Supabase signed URLs with `options={"download": orig_name}` on downloads, and sets `Cache-Control: no-store, no-cache, must-revalidate, private`, `Pragma: no-cache`, and `Expires: 0`.
6. **File Upload Filename Sanitization & Extension Blocking:**
   `_sanitize_original_filename()` ([backend/upload_handler.py](file:///d:/Job%20Application/backend/upload_handler.py#L67-L89)) strips path separators, control characters, and OS-unsafe punctuation while generating UUID object names (`{doc_type}_{uuid4().hex}.{ext}`). Dangerous script/executable extensions (`exe`, `html`, `htm`, `js`, `php`, `py`, `sh`, etc.) are rejected server-side alongside empty/oversized checks (`2 MB` photo, `10 MB` resume, `16 MB` `MAX_CONTENT_LENGTH`).
7. **HTTP Security Headers (Except Missing CSP) & Production Error Masking:**
   `apply_security_headers()` ([app.py](file:///d:/Job%20Application/app.py#L70-L84)) sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, and conditional `Strict-Transport-Security`. Database/storage exception strings are masked behind generic user messages when `APP_ENV=production` (`applications.py`, `candidate_auth.py`, `candidate_dashboard.py`, `admin.py`).
8. **Git History Hygiene for `.env` and Local Databases:**
   `git log --all --oneline -- ".env" "*.db" "uploads/*"` verified only `.gitkeep` placeholders were committed (`a16689c`); `.env`, `database/*.db`, and uploaded files were never committed.

---

## 5. Vulnerabilities Identified

| ID | Title | Severity | Classification | Primary Location |
| :--- | :--- | :--- | :--- | :--- |
| **VULN-01** | Cross-Account Application & Document Takeover via Unverified Mobile Auto-Linking | **High** | Confirmed vulnerability | `candidate_auth.py`, `candidate_dashboard.py`, `documents.py` |
| **VULN-02** | Suspended Candidate Login Bypass & Missing Brute-Force Lockout on `/register` | **High** | Confirmed vulnerability | `candidate_auth.py`, `auth.py`, `documents.py` |
| **VULN-03** | Unauthenticated Applicant PII Exposure on `/success/<app_code>` | **High** | Confirmed vulnerability | `applications.py`, `templates/applicant/success.html` |
| **VULN-04** | Stored / Reflected DOM-Based XSS in `skills` + Missing `Content-Security-Policy` | **High** | Confirmed vulnerability | `static/js/form.js`, `app.py`, `my_application.html` |
| **VULN-05** | Open Redirect via Unvalidated `next` Parameter on Admin & Candidate Logins | **Medium** | Confirmed vulnerability | `admin.py`, `candidate_auth.py`, `admin/login.html` |
| **VULN-06** | CSV Formula Injection in Admin Export (`/admin/export/csv`) | **Medium** | Confirmed vulnerability | `backend/routes/admin.py` |
| **VULN-07** | Dormant OTP Service Dev-Mode OTP Leakage on API Failure & Disabled Rate Limiter | **Medium** *(High if enabled)* | Confirmed vulnerability | `backend/otp_service.py`, `backend/routes/otp.py` |
| **VULN-08** | JSON List Payload CSRF Crash (500 DoS) & Unbounded Password / Text Field Lengths | **Medium** | Confirmed vulnerability | `backend/auth.py`, `backend/validation.py` |
| **VULN-09** | Volatile Unsynchronized Rate-Limiter & Missing Per-Account Global Lockout | **Medium** | Confirmed vulnerability | `backend/auth.py`, `admin.py`, `candidate_auth.py` |
| **VULN-10** | Missing Row-Level Security (RLS) Definitions in PostgreSQL Schema | **Medium** | Potential vulnerability requiring further verification | `schema_postgres.sql` |
| **VULN-11** | Permissive DOCX Archive Check, Unscanned Inline PDF Preview & Missing `noopener` | **Low** | Security improvement recommendation / Potential | `upload_handler.py`, `documents.py`, templates |
| **VULN-12** | Disclosed Project Ref / Test Credentials in Tracked Docs & Lack of Session Revocation | **Low** | Security improvement recommendation | `.env.example`, `README.md`, `backend/auth.py`, `config.py` |

*(Detailed evidence, exact file/function/route references, safe PoC verification steps, and recommended defensive fixes for every item appear in Sections 8, 9, and 10 below.)*

---

## 6. Bugs and Errors Identified

| ID | Title | Severity / Impact | Classification | Affected Files / Functions | Observed Behavior / Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **BUG-01** | **Eager Startup Import Crash on `.env` DB Auth Failure** | **High** (Blocks `python app.py` & unisolated `unittest` runs) | Confirmed bug | [app.py](file:///d:/Job%20Application/app.py#L137-L144), [backend/database.py](file:///d:/Job%20Application/backend/database.py#L373-L393), [tests/test_production_readiness.py](file:///d:/Job%20Application/tests/test_production_readiness.py#L11) | Running `python -c "import app"` with local `.env` immediately raises `psycopg2.OperationalError: FATAL: password authentication failed for user "postgres"`. Importing `app` executes `app = create_app()` -> `init_db()` at import time, crashing even offline test suites unless `DATABASE_URL` is overridden externally. |
| **BUG-02** | **Infinite Redirect Loop & Unhandled `TypeError` (500) When Logged-in Candidate Row Is Missing** | **High** (Session crash / redirect loop) | Confirmed bug | [backend/routes/candidate_dashboard.py](file:///d:/Job%20Application/backend/routes/candidate_dashboard.py#L106-L112), `#L146-L147`, `#L394-L395`, `#L439-L440`; [backend/routes/candidate_auth.py](file:///d:/Job%20Application/backend/routes/candidate_auth.py#L27-L28) | If a candidate DB record is removed while a signed cookie remains valid, `GET /dashboard` redirects to `/login`, which sees `is_candidate_logged_in() == True` and redirects back to `/dashboard/overview` (302 loop). Meanwhile `/dashboard/application`, `/dashboard/profile`, and `/dashboard/status` raise unhandled `TypeError: 'NoneType' object is not subscriptable` because they do not check `if not candidate:`. |
| **BUG-03** | **Broken `log_admin_activity()` Function Against Non-Existent Table** | **Medium** (Dead/failing audit logging) | Confirmed bug | [backend/auth.py](file:///d:/Job%20Application/backend/auth.py#L145-L156), [schema_postgres.sql](file:///d:/Job%20Application/schema_postgres.sql), [backend/database.py](file:///d:/Job%20Application/backend/database.py#L449-L556) | `log_admin_activity()` inserts into `admin_activity_logs`, a table defined in neither `schema_postgres.sql` nor `init_sqlite_db()`. Calling it prints `Failed to log admin activity: no such table: admin_activity_logs`, and zero admin routes invoke it. |
| **BUG-04** | **Unregistered `otp_bp` Blueprint References Missing Templates & Drops Rate Limit Tracking** | **Medium** (Dead/unusable feature if enabled) | Confirmed bug | [backend/routes/otp.py](file:///d:/Job%20Application/backend/routes/otp.py#L9-L161), [app.py](file:///d:/Job%20Application/app.py#L97-L102) | `otp_bp` is excluded from `app.py` (so `/forgot-password` returns `404`), yet `otp.py` renders `candidate/forgot_password.html`, `candidate/verify_otp.html`, and `candidate/reset_password.html` — none of which exist in `templates/candidate/` (`TemplateNotFound`). `otp.py` imports `record_failed_login` but never calls it, and `reset_password()` skips candidate ID lookup if `cursor.lastrowid` were `None`. |
| **BUG-05** | **Failing Automated Test (`test_render_yaml_and_env_example_configured`)** | **Low** (Test suite regression) | Confirmed bug | [tests/test_production_readiness.py](file:///d:/Job%20Application/tests/test_production_readiness.py#L391), [.gitignore](file:///d:/Job%20Application/.gitignore#L14) | Test asserts `'database/jobly.db' in gitignore`, whereas `.gitignore` now uses `database/*.db`. Running the 74-test suite produces **73 passed, 1 FAILED**, contradicting outdated `74/74` claims in `PROJECT_STATE.md` / `HANDOFF.md`. |
| **BUG-06** | **Candidate Edit-Lock Bypass via Duplicate Public Application & Mobile Mutation** | **Medium** (Workflow integrity bug) | Confirmed bug | [backend/routes/applications.py](file:///d:/Job%20Application/backend/routes/applications.py#L76-L130), [backend/routes/candidate_dashboard.py](file:///d:/Job%20Application/backend/routes/candidate_dashboard.py#L22-L35), `#L252-L263` | A candidate whose application is locked (`Under Review`) can still visit `/apply` while signed in and insert a duplicate `applications` row linked to their `candidate_id`; `get_candidate_application()` fetches `ORDER BY id DESC LIMIT 1`, masking prior records from the candidate dashboard. Also updating a reopened application resets `reopened_for_editing = 0` unconditionally even while status remains `'New'`. |
| **BUG-07** | **Out-of-Bounds Admin Pagination, Silent Invalid Status POST, Post-Commit File Deletion & Thread-Unsafe Pool Map** | **Low** | Confirmed bug | [backend/routes/admin.py](file:///d:/Job%20Application/backend/routes/admin.py#L114-L161), `#L235-L255`, `#L318-L334`; [backend/database.py](file:///d:/Job%20Application/backend/database.py#L159-L248) | (1) `page > total_pages` renders an empty table rather than clamping; (2) invalid `status` in `update_status()` silently redirects with no flash feedback; (3) `delete_application()` commits DB deletion before calling `remove_stored_file()` and ignores storage delete failures (risking orphan objects in Supabase); (4) `_pg_conn_last_used` is mutated across threads without `_pg_pool_lock`. |
| **BUG-08** | **Dead/Mismatched Frontend Scripts (`5 MB` vs `2 MB`), Wrong Test Artifact Hygiene & Stale Docs** | **Low** | Confirmed bug | [static/js/uploads.js](file:///d:/Job%20Application/static/js/uploads.js#L22), [static/js/applicant.js](file:///d:/Job%20Application/static/js/applicant.js), [static/js/application.js](file:///d:/Job%20Application/static/js/application.js), [config.py](file:///d:/Job%20Application/config.py#L68), [README.md](file:///d:/Job%20Application/README.md), [templates/candidate/auth.html](file:///d:/Job%20Application/templates/candidate/auth.html#L225) | `uploads.js` specifies `5 MB` photo limit (`2 MB` in server/active `form.js`), `applicant.js` targets nonexistent `/api/save-job/`, and `application.js` expects `.step-panel` multi-step HTML (none are loaded by active templates). `candidate/auth.html` drops `?next=` on POST `/register`. `TestConfig` points to shared `database/jobly_test.db` & `uploads/`, accumulating dummy test PDFs in workspace `uploads/resumes/`. `README.md` still advertises 24 tests and `admin`/`AdminPassword123!`. `.agents/` skill assets are tracked in Git. |

---

## 7. Severity Classification

| Severity | Vulnerability Count | Bug Count | Items |
| :--- | :---: | :---: | :--- |
| **Critical** | 0 | 0 | None (note: `VULN-07` becomes **High/Critical** immediately if `otp_bp` is registered without fixing WhatsApp exception handling). |
| **High** | 4 | 2 | **VULN-01** (IDOR / Account Takeover via Mobile Auto-Linking), **VULN-02** (Suspended Login & Brute-Force Bypass on `/register`), **VULN-03** (Public `/success/<app_code>` PII Leak), **VULN-04** (Stored/Reflected DOM XSS in `skills` + Missing CSP), **BUG-01** (Import-Time DB Auth Crash), **BUG-02** (Missing Candidate 500 `TypeError` & Redirect Loop). |
| **Medium** | 6 | 3 | **VULN-05** (Open Redirect), **VULN-06** (CSV Formula Injection), **VULN-07** (Dormant OTP Dev-Mode Leak & Uncounted Rate Limit), **VULN-08** (JSON List 500 DoS in CSRF & Unbounded Password/Text Fields), **VULN-09** (Volatile/Lock-Free IP-Bypassable Rate Limiter), **VULN-10** (Potential Missing Supabase RLS Policies), **BUG-03** (Missing `admin_activity_logs` Table), **BUG-04** (Missing OTP Templates), **BUG-06** (Duplicate `/apply` Edit-Lock Bypass). |
| **Low** | 2 | 3 | **VULN-11** (DOCX ZIP Signature & Inline PDF/Tabnabbing Hardening), **VULN-12** (Tracked Project Ref/Defaults & Lack of Session Revocation), **BUG-05** (`test_render_yaml_and_env_example_configured` Failure), **BUG-07** (Pagination/Deletion Ordering/Thread Map), **BUG-08** (Orphan Scripts, Test DB/Uploads Pollution, Stale Docs). |
| **Informational** | Included under Low/Notes | — | Unverified live Supabase/Render dashboard configurations and unavailable external CLI scanners documented in Section 12. |

---

## 8. Detailed Evidence & Affected Files / Functions / Routes

### VULN-01 — Cross-Account Application & Document Takeover via Unverified Mobile Auto-Linking (High — Confirmed)
- **Affected Locations:**
  - `POST /apply`: [`index()`](file:///d:/Job%20Application/backend/routes/applications.py#L22-L132)
  - `POST /register`: [`register()`](file:///d:/Job%20Application/backend/routes/candidate_auth.py#L72-L127)
  - Candidate Portal Helpers: [`get_candidate_application()`](file:///d:/Job%20Application/backend/routes/candidate_dashboard.py#L19-L35), [`my_application()`](file:///d:/Job%20Application/backend/routes/candidate_dashboard.py#L139-L275)
  - Document Authorization: [`check_document_access()`](file:///d:/Job%20Application/backend/routes/documents.py#L33-L48)
- **Code Evidence:**
  - In `register()` (`candidate_auth.py:117-121`), immediately after creating an unverified candidate account, the server executes:
    ```sql
    UPDATE applications SET candidate_id = ? WHERE mobile = ? AND (candidate_id IS NULL OR candidate_id = 0)
    ```
  - Neither `/apply` nor `/register` verifies phone ownership (OTP verification is disabled).
  - Separately, in `check_document_access()` (`documents.py:44-47`), if a logged-in candidate has a matching mobile number (`app_row["mobile"] == cand["mobile"]`), access is granted **even when `app_row["candidate_id"]` already equals a different candidate's ID** (since an applicant can alter `mobile` in `my_application()`, line 255).

### VULN-02 — Suspended Candidate Bypass & Missing Brute-Force Lockout on `/register` (High — Confirmed)
- **Affected Locations:**
  - `POST /register`: [`register()`](file:///d:/Job%20Application/backend/routes/candidate_auth.py#L84-L101)
  - Auth Decorators/Helpers: [`is_candidate_logged_in()`](file:///d:/Job%20Application/backend/auth.py#L78-L80), [`candidate_required()`](file:///d:/Job%20Application/backend/auth.py#L92-L100), [`get_current_candidate()`](file:///d:/Job%20Application/backend/auth.py#L82-L90)
- **Code Evidence:**
  - `POST /login` (`candidate_auth.py:49`) rejects non-Active candidates (`if candidate["status"] != "Active":`). However, `POST /register` (`candidate_auth.py:92-98`) checks `check_password_hash(existing["password_hash"], cleaned.get("password", ""))` and calls `login_candidate(...)` with zero `status` verification.
  - `register()` initializes `ip_key = f"cand_reg_{request.remote_addr}"` (`line 84`) and calls `is_rate_limited(ip_key)` (`line 85`), yet **`record_failed_login(ip_key)` is never called** anywhere in `register()`.
  - `is_candidate_logged_in()` checks only `session.get("is_candidate") and session.get("candidate_id")` without reading `candidates.status`, so suspended candidates with existing cookies stay authenticated across `/dashboard/*` and `/documents/*`.

### VULN-03 — Public PII Exposure on `/success/<app_code>` (High — Confirmed)
- **Affected Locations:**
  - `GET /success/<app_code>`: [`success()`](file:///d:/Job%20Application/backend/routes/applications.py#L149-L157)
  - Template: [`templates/applicant/success.html`](file:///d:/Job%20Application/templates/applicant/success.html#L49-L78)
- **Code Evidence:**
  - `success(app_code)` has no `@candidate_required`, `@admin_required`, or session ownership check (`session`), querying `applications WHERE application_id = ?` and outputting `application_id`, `full_name`, `email`, `mobile`, `qualification`, `candidate_type`, and `submitted_at`.

### VULN-04 — Stored / Reflected DOM XSS in `skills` & Missing `Content-Security-Policy` (High — Confirmed)
- **Affected Locations:**
  - Client JS: [`renderSkills()`](file:///d:/Job%20Application/static/js/form.js#L372-L381)
  - Templates: [`templates/candidate/my_application.html`](file:///d:/Job%20Application/templates/candidate/my_application.html#L456), [`templates/applicant/index.html`](file:///d:/Job%20Application/templates/applicant/index.html#L464)
  - Security Headers: [`apply_security_headers()`](file:///d:/Job%20Application/app.py#L70-L84)
- **Code Evidence:**
  - Line 379 of `static/js/form.js` writes raw skill strings into HTML:
    `tag.innerHTML = skill + ' <button type="button" ...';`
  - On page load (`form.js:365-370`), `#skillsHidden` (populated from saved DB `application.skills` in `my_application.html` or `request.form` on validation error in `index.html`) is split by comma and rendered via `renderSkills()`, executing HTML event-handler payloads (`<img src=x onerror=...>`).
  - `apply_security_headers()` in `app.py` configures `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and `Strict-Transport-Security`, with no `Content-Security-Policy` header. (Admin template `application_details.html:214` safely uses Jinja2 auto-escaping `{{ skill.strip() }}`.)

### VULN-05 — Open Redirect on Admin and Candidate Logins (Medium — Confirmed)
- **Affected Locations:**
  - `GET/POST /admin/login`: [`login()`](file:///d:/Job%20Application/backend/routes/admin.py#L29-L43), [`templates/admin/login.html`](file:///d:/Job%20Application/templates/admin/login.html#L77)
  - `POST /login`: [`login()`](file:///d:/Job%20Application/backend/routes/candidate_auth.py#L56-L57)
- **Code Evidence:**
  - `next_url = request.args.get("next") or url_for(...)` -> `return redirect(next_url)` without verifying `urlparse(next_url).netloc == ""` and `scheme == ""`.

### VULN-06 — CSV Formula Injection in Admin Export (Medium — Confirmed)
- **Affected Locations:**
  - `GET /admin/export/csv`: [`export_csv()`](file:///d:/Job%20Application/backend/routes/admin.py#L359-L404)
- **Code Evidence:**
  - Lines 388-396 write raw applicant strings (`full_name`, `address_line1`, `institution`, `skills`, `admin_remarks`, etc.) straight to `csv.writer(output)` without prefix sanitization (`=`, `+`, `-`, `@`, `\t`, `\r`).

### VULN-07 — Dormant OTP Service Dev-Mode Leakage & Non-Functional Rate Limiter (Medium — Confirmed in Code; Mitigated Only While `otp_bp` Unregistered)
- **Affected Locations:**
  - [`send_whatsapp_message()`](file:///d:/Job%20Application/backend/otp_service.py#L33-L84), [`create_and_dispatch_otp()`](file:///d:/Job%20Application/backend/otp_service.py#L86-L117), [`verify_otp_submission()`](file:///d:/Job%20Application/backend/otp_service.py#L120-L166)
  - [`forgot_password()`](file:///d:/Job%20Application/backend/routes/otp.py#L14-L51), [`resend_otp()`](file:///d:/Job%20Application/backend/routes/otp.py#L86-L102), [`reset_password()`](file:///d:/Job%20Application/backend/routes/otp.py#L105-L161)
- **Code Evidence:**
  - `otp_service.py:81-83`: Any exception during `urllib.request.urlopen()` falls back to `return True, f"Delivery notice: {str(e)}", True` (`is_dev=True`), returning plaintext `"dev_otp": otp` to `otp.py:42, 95` (`session["reset_dev_otp"]`), which passes it to `verify_otp.html`.
  - `otp.py:24-27` checks `is_rate_limited(ip_key)` but never calls `record_failed_login(ip_key)`; `resend_otp()` lacks any rate check/cooldown; `verify_otp_submission()` performs non-atomic read-then-update allowing concurrent attempt-limit races.

### VULN-08 — Unhandled JSON Array CSRF Crash & Unbounded Passwords / Input Lengths (Medium — Confirmed)
- **Affected Locations:**
  - [`check_csrf()`](file:///d:/Job%20Application/backend/auth.py#L32-L40)
  - [`validate_application_form()`](file:///d:/Job%20Application/backend/validation.py#L101-L223), [`validate_candidate_registration()`](file:///d:/Job%20Application/backend/validation.py#L267-L280), [`validate_password_change()`](file:///d:/Job%20Application/backend/validation.py#L341-L353), [`update_status()`](file:///d:/Job%20Application/backend/routes/admin.py#L232)
- **Code Evidence:**
  - `auth.py:36` assumes JSON payloads are dicts (`request.get_json(silent=True).get("csrf_token")`), raising `AttributeError` when a valid JSON list (`[1,2,3]`) is posted.
  - Password validation enforces `>= 6` characters with no upper bound (`generate_password_hash` executes `scrypt` over `150,000+` chars cleanly until Werkzeug's 500 KB form cap triggers 413). No server-side length limit on `email`, `institution`, `address_line2`, `company_name`, `job_title`, or `admin_remarks`.

### VULN-09 — In-Memory Unsynchronized Rate Limiter & Per-Account Brute-Force Exposure (Medium — Confirmed)
- **Affected Locations:**
  - [`LOGIN_ATTEMPTS`](file:///d:/Job%20Application/backend/auth.py#L9-L60)
  - [`admin.login()`](file:///d:/Job%20Application/backend/routes/admin.py#L31-L45), [`candidate_auth.login()`](file:///d:/Job%20Application/backend/routes/candidate_auth.py#L37-L60)
- **Code Evidence:**
  - Keys include client IP (`f"admin_login_{request.remote_addr}_{username}"`), stored in a plain module-level `dict` without a `threading.Lock`, wiped on Render Free Tier spin-down or deploy, and bypassable by rotating client IPs (no global per-account lockout). On Render (`ProxyFix(x_for=1)`), single-hop client IP extraction depends on Render stripping/appending `X-Forwarded-For` cleanly.

### VULN-10 — Potential Missing PostgreSQL Row-Level Security (RLS) Policies (Medium — Potential)
- **Affected Location:** [`schema_postgres.sql`](file:///d:/Job%20Application/schema_postgres.sql#L1-L125)
- **Code Evidence:**
  - All 6 tables (`admins`, `candidates`, `applications`, `application_status_history`, `password_reset_otps`, `application_deletion_audit`) are created in `public` schema with no `ENABLE ROW LEVEL SECURITY` DDL. If Supabase PostgREST/Data API is active with an exposed publishable/anon key, table privacy depends solely on dashboard RLS policies not inspectable locally.

### VULN-11 — Upload Archive Verification, Inline PDF Preview & Link Hardening (Low — Recommendation / Potential)
- **Affected Locations:**
  - [`verify_file_signature()`](file:///d:/Job%20Application/backend/upload_handler.py#L39-L65)
  - [`view_resume()`](file:///d:/Job%20Application/backend/routes/documents.py#L103-L125)
  - Templates: [`application_details.html`](file:///d:/Job%20Application/templates/admin/application_details.html#L9), `#L250`, `#L278`, `#L294`, `#L297`; [`base_admin.html`](file:///d:/Job%20Application/templates/admin/base_admin.html#L57), `#L151`; [`my_application.html`](file:///d:/Job%20Application/templates/candidate/my_application.html#L573)
- **Code Evidence:**
  - `MAGIC_SIGNATURES["docx"]` checks only `PK\x03\x04` (any ZIP archive); `txt` decodes first `1024` bytes; no AV malware scan or PDF JS stripping; `view_resume` serves `as_attachment=False` into `<iframe>`; external/new-tab links with `target="_blank"` omit `rel="noopener noreferrer"`.

### VULN-12 — Tracked Project Metadata / Test Defaults & Session Revocation Gaps (Low — Recommendation)
- **Affected Locations:**
  - [`.env.example`](file:///d:/Job%20Application/.env.example#L4-L44), [`README.md`](file:///d:/Job%20Application/README.md#L53-L66), [`config.py`](file:///d:/Job%20Application/config.py#L57), `#L73-L74`, [`backend/auth.py`](file:///d:/Job%20Application/backend/auth.py#L64-L117)
- **Code Evidence:**
  - `.env.example` discloses exact Supabase ref (`mhbdtmangeursnbaclda`) and `vamsa`/`vamsa@1234` defaults; `README.md` contains `admin`/`AdminPassword123!` and personal mobile `7019763009`. Sessions last `12 hours` without server-side session version / revocation support upon password change or account suspension.

---

## 9. Safe Reproduction Steps

All steps below were verified safely offline against an isolated temporary SQLite instance in `%TEMP%` with `WTF_CSRF_ENABLED=True` (zero mutations to production or workspace databases):

1. **VULN-01 (Cross-Account Application Takeover & Mobile IDOR):**
   - Submit a legitimate application via `POST /apply` unauthenticated with `mobile = 9111222333`, `address_line1 = 123 Secret Villa`, and a sample PDF resume (`id = 1`). Note redirect to `GET /success/APP-2026-...`.
   - From a separate unauthenticated client, submit `POST /register` with `mobile = 9111222333` and any new password.
   - Request `GET /dashboard/application` (`200 OK`, returns victim's DOB & address) and `GET /documents/resume/1` (`200 OK`, streams victim's `%PDF-1.4` bytes).
   - *Cross-candidate mobile check:* Create Candidate A (`9000000001`) with an application (`candidate_id = A`) where `mobile = 9000000002` (Candidate B's mobile). As Candidate B (`9000000002`), request `GET /documents/resume/<app_id>` -> returns `200 OK` with Candidate A's resume.
2. **VULN-02 (Suspended Login & Brute-Force Bypass on `/register`):**
   - Mark candidate `9111222333` as `status = 'Suspended'` in `candidates`.
   - Submit valid password to `POST /login` -> blocked with suspended warning.
   - Submit same `mobile = 9111222333` and matching password to `POST /register` -> returns `302` redirect to `/dashboard/overview` with active session cookie (`200 OK` on `/dashboard`).
   - Send 10+ consecutive wrong passwords for `9111222333` to `POST /register` -> lockout never triggers.
3. **VULN-03 (Unauthenticated `/success/<app_code>` PII Leak):**
   - From a fresh unauthenticated client, send `GET /success/<valid_app_code>` -> returns `200 OK` containing full name, email, mobile, and qualification.
4. **VULN-04 (Stored/Reflected DOM XSS in `skills` + Missing CSP):**
   - Submit application or edit `/dashboard/application` with `skills = "<img src=x onerror=alert(1)>"`. Inspect response headers on `GET /` (`Content-Security-Policy` is absent). On page load in browser, `form.js:379` sets `tag.innerHTML` to the unescaped payload.
5. **VULN-05 (Open Redirect):**
   - Submit valid admin credentials to `POST /admin/login?next=https://evil.example/phish` (or valid candidate credentials to `POST /login?next=https://evil.example/cand`) -> server responds `302` with `Location: https://evil.example/...`.
6. **VULN-06 (CSV Formula Injection):**
   - Create an application with `full_name = =CMD("calc")` and `skills = +1+1`. Authenticated as admin, request `GET /admin/export/csv` -> response `200` (`text/csv`) contains unescaped `=CMD("calc")` and `+1+1`.
7. **VULN-07 (Dormant OTP API-Failure Leak):**
   - Mock `urllib.request.urlopen` raising `RuntimeError('API down')` with dummy `WHATSAPP_ACCESS_TOKEN` / `WHATSAPP_PHONE_NUMBER_ID` set, and call `create_and_dispatch_otp('9111222333')` -> returns `{"is_dev": True, "dev_otp": "<6-digit-otp>", "info": "Delivery notice: API down"}`. (`GET /forgot-password` currently returns `404` because `otp_bp` is unregistered.)
8. **VULN-08 (JSON Array CSRF Crash & Long Passwords):**
   - Send `POST /apply` with `Content-Type: application/json` and body `[1, 2, 3]` -> raises unhandled `AttributeError: 'list' object has no attribute 'get'`.
   - Submit `POST /register` with a `150,000`-character password -> accepted (`302` redirect to `/dashboard/overview`).
9. **BUG-01 & BUG-02 (Import Crash & Missing Candidate Crash/Loop):**
   - Execute `python -c "import app"` with current workspace `.env` -> fails with `psycopg2.OperationalError: FATAL: password authentication failed for user "postgres"`.
   - Delete a logged-in candidate row from `candidates` while holding its session cookie: `GET /dashboard` loops (`302 /login` -> `302 /dashboard/overview`), while `GET /dashboard/application`, `/dashboard/profile`, and `/dashboard/status` raise `TypeError: 'NoneType' object is not subscriptable`.

---

## 10. Recommended Fixes

*(Documented strictly as defensive recommendations; none were applied to the codebase.)*

1. **Require Phone Ownership Verification Before Linking Applications (`VULN-01`):**
   Do not link unauthenticated applications to new candidate accounts solely on unverified `mobile` match in `/register`. Require OTP/email confirmation before associating pre-existing applications, prevent logged-in candidates from changing `mobile` onto another candidate's registered number in `my_application()`, and update `check_document_access()` (`documents.py:44-47`) so that when `app_row["candidate_id"]` is non-null, ONLY `app_row["candidate_id"] == cand["id"]` grants candidate access (do not fall back to `mobile` matching across distinct `candidate_id` values).
2. **Harden `/register` Auth Path & Enforce Account Active Status Globally (`VULN-02`):**
   Separate registration from login strictly (reject already-registered mobile numbers on `/register` rather than silently signing in; if auto-login stays, enforce `existing["status"] == "Active"` AND call `record_failed_login()` on failure). Validate `candidate = get_current_candidate()` and `candidate["status"] == "Active"` centrally inside `is_candidate_logged_in()` / `@candidate_required` / `check_document_access()`, clearing the session immediately if missing or suspended (`BUG-02`).
3. **Restrict `/success/<app_code>` PII Access (`VULN-03`):**
   Store the newly created `app_code` (or a signed one-time view token) in `session` during `/apply` POST and require either matching `session` authorization, logged-in owner `candidate_id`, or `@admin_required` to view detailed PII on `/success/<app_code>` (or display only the anonymous confirmation code when unauthenticated).
4. **Eliminate DOM XSS & Add Restrictive Content Security Policy (`VULN-04`):**
   Replace `tag.innerHTML = skill + ...` in [static/js/form.js](file:///d:/Job%20Application/static/js/form.js#L379) with safe DOM APIs (`document.createTextNode(skill)` + `document.createElement('button')`). Move inline `<script>` / `onclick=` handlers into external static JS files and deploy a strict `Content-Security-Policy` header (`default-src 'self'; script-src 'self'; object-src 'none'; frame-ancestors 'self'`).
5. **Validate Login Redirect Targets (`VULN-05`):**
   Parse `next_url` with `urllib.parse.urlparse()` and permit redirects ONLY when `scheme == ""`, `netloc == ""`, and the path begins with a single `/` (not `//`).
6. **Neutralize CSV Formulas (`VULN-06`):**
   Prefix exported CSV string cells beginning with `=`, `+`, `-`, `@`, `\t`, or `\r` with a leading single quote (`'`) in `export_csv()`.
7. **Fix Dormant OTP Controls Before Ever Enabling `otp_bp` (`VULN-07`, `BUG-04`):**
   Remove `is_dev=True` fallback on WhatsApp exceptions in `otp_service.py` (`return False, ..., False` in production), allow dev OTP display strictly when `APP_ENV in ("development", "testing") and not WHATSAPP_ACCESS_TOKEN`, build and test the 3 missing OTP templates, wire `record_failed_login()` + cooldowns onto `/forgot-password` and `/resend-otp`, use atomic SQL `UPDATE ... RETURNING` for OTP attempt counters, and return generic non-enumerating messages.
8. **Harden CSRF JSON Parsing, Validation Bounds & Rate Limiting (`VULN-08`, `VULN-09`, `BUG-07`):**
   Ensure `check_csrf()` checks `isinstance(json_body, dict)` before calling `.get("csrf_token")`; add max lengths (`<= 128` chars on passwords, sensible bounds on remarks/text fields); add a `threading.Lock` around `_pg_conn_last_used` & `LOGIN_ATTEMPTS`, enforce per-account lockout alongside IP limits (or Redis-backed `Flask-Limiter` for multi-instance persistence), and use `ProxyFix(x_for=...)` matched strictly to verified Render proxy hops.
9. **Database RLS, Startup Resilience & Test Alignment (`VULN-10`, `BUG-01`, `BUG-03`, `BUG-05`, `BUG-08`):**
   Enable RLS policies on all 6 Supabase `public` schema tables (deny-by-default for `anon`/`authenticated` PostgREST roles while server backend connects as Postgres role/service secret); either implement `admin_activity_logs` cleanly in `schema_postgres.sql` + `database.py` or remove the dead `log_admin_activity()` helper; avoid calling `init_db()` blindly on module import or guard startup clearly for offline test tooling; reconcile `test_production_readiness.py` with `database/*.db` in `.gitignore`; configure `TestConfig` to use `tempfile.mkdtemp()` for SQLite/uploads; strip/rotate sensitive metadata and unused JS (`applicant.js`, `application.js`, `uploads.js`).

---

## 11. Tests Executed and Exact Results

All tests were executed using **isolated temporary SQLite paths (`tempfile.mkdtemp`)** and shell-scoped `$env:DATABASE_URL="sqlite"` so that `database/*.db`, `uploads/*`, `.env`, and Supabase production records remained completely unmodified (verified `Files before: 353, after: 353` and `git status --short` clean).

| Check / Command | Scope & Conditions | Observed Result |
| :--- | :--- | :--- |
| `python -W default` full `unittest` discovery (`tests/`) | All 74 tests in 9 test modules; `TestConfig` paths isolated in `%TEMP%` with `DATABASE_URL=sqlite` | **73 Passed, 1 FAILED** in `41.386s`. **Failed:** `test_render_yaml_and_env_example_configured` (`tests/test_production_readiness.py:391` expects `"database/jobly.db"` while `.gitignore` uses `database/*.db`). |
| `python -c "import app"` (default local environment) | Unmodified workspace `.env` | **FAILED at import (`OperationalError`):** `connection to server at "aws-1-ap-southeast-2.pooler.supabase.com" ... failed: FATAL: password authentication failed for user "postgres"`. |
| Isolated PoC Verification Scripts (Scripts 1 & 2) | Flask `test_client()` against temp SQLite with `WTF_CSRF_ENABLED=True` | Verified empirically: CSRF blocks (`400`); Public `/success/<app_code>` PII leak (`200`); Unverified mobile takeover (`200` resume & dashboard); Suspended bypass via `/register` (`302`); `/register` missing brute-force limit (`False` after 10 failures); Suspended active dashboard access (`200`); Cross-candidate mobile doc leak (`200`); Open redirects (`302` to `https://evil.example`); Candidate deleted crash (`TypeError`) & loop (`302`); CSV formula export (`=CMD`); Missing `admin_activity_logs` table error; Missing CSP (`None`); `/forgot-password` (`404`); Mocked WhatsApp outage dev-OTP leak (`is_dev=True`); JSON list POST CSRF `AttributeError`; 150 KB password accepted (`302`, `0.374s`); XFF different-IP rate-limit bypass (`True`). |
| Git History & File Integrity Checks (`git ls-files`, `git log --all`) | Read-only repository inspection | Verified zero `.env`, `*.db`, or uploaded documents in Git history (`a16689c` to `80c10ca`). |
| `python -m pip check` & `python -m pip list` | Local Python 3.13 environment | All 6 `requirements.txt` packages present with no conflicts among them; unrelated global packages (`easyocr`, Google protobuf packages) report pre-existing global version warnings. |

---

## 12. Checks That Could Not Be Completed

1. **Live Production Supabase PostgreSQL & Live Render Deployment Verification:**
   Local `.env` failed PostgreSQL password authentication against Supabase Session Pooler (`FATAL: password authentication failed for user "postgres"`), and per strict audit rules, no external mutations, brute-force probes, or credential alterations were run against the live Render deployment or production Supabase database.
2. **Supabase Dashboard Settings, Row-Level Security (RLS), and Storage Bucket Policies:**
   Dashboard-level bucket privacy flags (`photos`/`resumes`), PostgREST exposure of `public` tables under `anon`/`publishable` keys, and live `SUPABASE_URL`/`SUPABASE_SECRET_KEY` values in Render could not be inspected from local source files alone.
3. **Render Environment Variable & Reverse Proxy Hop Verification:**
   Actual `SECRET_KEY`, `DATABASE_URL`, `SUPABASE_SECRET_KEY`, `ADMIN_DEFAULT_PASSWORD`, and exact proxy header behavior inside the live Render environment (`sync: false` in `render.yaml`) cannot be verified locally.
4. **Automated Static & Dependency Security Scanners (`pip-audit`, `safety`, `bandit`):**
   Inspected installed packages via `pip list`; none of `pip-audit`, `safety`, or `bandit` are installed in the environment, and installing packages was strictly prohibited under the read-only audit rules. Automated CVE scanning against PyPI advisories should be run cleanly in CI (`pip-audit -r requirements.txt`).
5. **Interactive Browser Dynamic Execution & Full JS Lint:**
   No live browser exploitation was executed against running pages (DOM XSS `renderSkills()` behavior was confirmed via exact source-code inspection of `static/js/form.js:365-380`, HTML templates, header verification `Content-Security-Policy: None`, and DB round-trip payload persistence test).

---

## 13. Overall Security Assessment

The VAMSA Job Application Portal implements a solid security foundation in several core areas — notably parameterized SQL across all endpoints, CSRF enforcement across browser forms, private Supabase Storage integration with short-lived (`600s`) signed URLs and no-cache headers, upload magic-byte verification, and fail-fast production startup checks in `app.py` and `config.py`.

However, **the application is NOT yet ready for high-assurance production security without remediation**, primarily due to **four confirmed High-severity vulnerabilities** (`VULN-01` through `VULN-04`) and **two High-impact operational bugs** (`BUG-01`, `BUG-02`). Most urgently, **unverified mobile-number auto-linking and mobile-based document authorization (`VULN-01`)** combined with **the `/register` suspended-account & brute-force bypass (`VULN-02`)** undermine candidate privacy and access boundaries, while **public PII exposure on `/success/<app_code>` (`VULN-03`)** and **DOM XSS in `skills` without CSP (`VULN-04`)** expose applicant data directly.

Addressing the top 4 High vulnerabilities, fixing the JSON-list CSRF crash and missing-candidate guards, neutralizing CSV export formulas, hardening login redirects, verifying Supabase PostgreSQL RLS policies in the dashboard, and repairing local `.env` connectivity and the stale `.gitignore` test assertion will bring the application to a strong production security baseline.
