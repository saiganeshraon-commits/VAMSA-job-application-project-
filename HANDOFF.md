# Handoff Documentation – VAMSA Job Application Portal

## 1. Project Overview & Status
- **Platform Name:** VAMSA Job Application Portal & Recruitment Management Platform
- **Version:** 6.0.0 (Phases 1, 2 & 3 Complete — Render Production Readiness)
- **Status:** **Production Ready & Verified** (74/74 Automated Tests Passing with `-W default`; Live Supabase PostgreSQL 17.12 & Private Storage Verified; Local `.env` & DBs Untouched).
- **Next Step:** Awaiting explicit user approval before GitHub commit/push and Render deployment.

# git remote set-url origin https://gitlab.com/vamsa-projects/job-application-portal.git
# git remote set-url origin https://github.com/Akhil2605/vamsa-job-application-portal.git
---

## 2. Summary of Changes by Phase

### Phase 1 — Direct Supabase Storage & Config Enforcement
- [backend/upload_handler.py](file:///d:/Job%20Application/backend/upload_handler.py): Streams validated photos/resumes directly to Supabase Storage and persists canonical `supabase://<bucket>/<filename>` URIs cleanly without leaving local files on disk. Fail-fast in production if Supabase Storage is unavailable.
- [backend/supabase_storage.py](file:///d:/Job%20Application/backend/supabase_storage.py): Requires `SUPABASE_SECRET_KEY` / `SUPABASE_SERVICE_ROLE_KEY`; removed `SUPABASE_PUBLISHABLE_KEY` fallback.
- [app.py](file:///d:/Job%20Application/app.py): Validates Supabase Storage config at startup.

### Phase 2 — Candidate Workflows, Signed Downloads & Cross-OS Paths
- [backend/routes/candidate_dashboard.py](file:///d:/Job%20Application/backend/routes/candidate_dashboard.py): Added `has_existing_document()` for `supabase://` URIs so profile completion stays accurate and reopened applications can be edited without re-uploading documents.
- [backend/routes/documents.py](file:///d:/Job%20Application/backend/routes/documents.py): Enforced owner/admin checks, shortened signed URL TTL to `600s`, added `download_name` for `/documents/download/<doc_type>/<id>`, and attached `Cache-Control: no-store, no-cache, must-revalidate, private`, `Pragma: no-cache`, and `Expires: 0` headers.
- [backend/supabase_storage.py](file:///d:/Job%20Application/backend/supabase_storage.py), [backend/routes/admin.py](file:///d:/Job%20Application/backend/routes/admin.py): Cross-OS `\` / `/` path parsing, `stored_name` fallback, explicit bucket deletion, removed duplicate delete call in `admin.py`.
- [backend/upload_handler.py](file:///d:/Job%20Application/backend/upload_handler.py): Unicode original filename support (Telugu/Hindi/non-ASCII) paired with safe ASCII UUID stored names.
- [app.py](file:///d:/Job%20Application/app.py): Single-hop `ProxyFix` enabled in production behind Render TLS proxy.

### Phase 3 — Render Production Readiness
- [backend/database.py](file:///d:/Job%20Application/backend/database.py): Tuned `ThreadedConnectionPool(minconn=1, maxconn=5, connect_timeout=15, ...)` for Render `--workers 1 --threads 4` and added fast `pg_tables` table check in `init_postgres_db()` to skip redundant DDL execution when all 6 tables already exist.
- [app.py](file:///d:/Job%20Application/app.py): Added `_validate_production_app_config()` (non-default `SECRET_KEY`, mandatory `SESSION_COOKIE_SECURE = True` / `HTTPONLY` / `SameSite=Lax`), `@app.after_request` security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, `Permissions-Policy`, conditional HSTS), `SKIP_DB_INIT_ON_STARTUP` flag, and production-safe `__main__` (`debug=False`, `0.0.0.0:$PORT`).
- [backend/routes/applications.py](file:///d:/Job%20Application/backend/routes/applications.py), [backend/routes/candidate_auth.py](file:///d:/Job%20Application/backend/routes/candidate_auth.py), [backend/routes/candidate_dashboard.py](file:///d:/Job%20Application/backend/routes/candidate_dashboard.py), [backend/routes/admin.py](file:///d:/Job%20Application/backend/routes/admin.py): Masked internal DB/storage exception strings when `APP_ENV=production` while logging full details server-side.
- [Procfile](file:///d:/Job%20Application/Procfile), [render.yaml](file:///d:/Job%20Application/render.yaml), [.env.example](file:///d:/Job%20Application/.env.example): Configured Gunicorn Render deployment (`web: gunicorn --workers 1 --threads 4 --timeout 120 --bind 0.0.0.0:$PORT app:app`, Python `3.13.3`, `plan: free`, `healthCheckPath: /`).
- [tests/test_production_readiness.py](file:///d:/Job%20Application/tests/test_production_readiness.py): Added 12 production readiness & end-to-end tests.

---

## 3. Verified Commands & Results

```powershell
python -W default -m unittest discover tests
# Observed Result: Ran 74 tests in 25.793s — OK (0 warnings)

python scripts/test_db_connection.py
# Observed Result: [SUMMARY] Health check completed: PASS
# PostgreSQL 17.12; Tables: admins (1), candidates (0), applications (1),
# application_status_history (0), password_reset_otps (0), application_deletion_audit (5)
# Storage Buckets Present: ['photos', 'resumes']

```

---

## 4. Render Deployment Environment Variables Checklist

Set these in the Render Web Service Environment tab (`sync: false` secrets must NOT be committed to Git):
- `APP_ENV=production`
- `SECRET_KEY=<unique random string >= 32 chars>`
- `DATABASE_URL=<Supabase PostgreSQL Session Pooler URI with URL-encoded password>`
- `SUPABASE_URL=https://<project-ref>.supabase.co`
- `SUPABASE_SECRET_KEY=<Supabase Secret / Service Role Key>`
- `SUPABASE_PHOTO_BUCKET=photos`
- `SUPABASE_RESUME_BUCKET=resumes`
- `ADMIN_DEFAULT_USERNAME=<admin username>` (used only when `admins` table is empty)
- `ADMIN_DEFAULT_PASSWORD=<strong admin password>` (used only when `admins` table is empty)
