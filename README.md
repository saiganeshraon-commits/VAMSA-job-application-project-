# 📝 Job Application Submission Website

A Google Forms-style job application website with a built-in admin panel, built with **Python, Flask, SQLite, and CSS/JavaScript**.

## ✨ Features

### Applicant Side
- Clean 7-section application form: personal, contact, address, education, experience & skills, document uploads, and consent
- Live age calculation, skill tags, and Fresher/Experienced toggle
- Photo (max 2 MB) and resume (max 10 MB) upload with drag-and-drop and preview
- Confirmation page with a unique Application Reference ID

### Admin Side
- Secure login with rate limiting and CSRF protection
- Dashboard with total, today's, fresher, and experienced application counts
- Searchable, filterable, paginated applications list
- Candidate details page with photo/resume preview and downloads
- Update status (New, Under Review, Shortlisted, Selected, Rejected) and add remarks
- Printable candidate view, CSV export, and permanent delete

## 🔒 Security

- File type checks using magic bytes, not just extensions
- Random file names and path traversal protection
- Hashed admin password (PBKDF2-SHA256)
- Login rate limiting (10-minute block after repeated failures)
- Honeypot field to block spam bots

## 🚀 Quick Start

**Requirements:** Python 3.13

```bash
# 1. Install packages
pip install -r requirements.txt

# 2. (Optional) Run tests
python -m unittest discover tests

# 3. Start the server
python app.py
```

## 🔗 Pages

| Page | URL |
|------|-----|
| Application Form | http://127.0.0.1:5000/ |
| Admin Login | http://127.0.0.1:5000/admin/login |
| Admin Dashboard | http://127.0.0.1:5000/admin/dashboard |
| All Applications | http://127.0.0.1:5000/admin/applications |

**Default admin login:** `admin` / `AdminPassword123!`
> ⚠️ Change the default password before using this in a real setting.

## 🧪 Tests

24 unit and integration tests covering the application form, admin features, authentication, and file uploads.

## 👨‍💻 Developer

| | |
|---|---|
| **Name** | Akhil B |
| **College** | Ballari Institute of Technology & Management |
| **Contact** | 7019763009 |