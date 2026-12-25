# Open Elective Selection Management System (OE-I) — AY 2026-27

A full-stack **Python Flask + MySQL + Bootstrap 5** web portal for managing engineering Open Elective – I (OE-I) selections, dynamic branch eligibility validation, race-condition-safe seat allocation, administrative corrections with audit logging, and CSV/Excel exports.

---

## Tech Stack
- **Frontend:** HTML5, CSS3, Bootstrap 5.3, Bootstrap Icons, Vanilla JavaScript
- **Backend:** Python Flask (modular Blueprints + Flask-WTF CSRF protection)
- **Database:** MySQL (InnoDB transactions with `SELECT ... FOR UPDATE` row-level locking)
- **Exports:** CSV (UTF-8) & Excel (`.xlsx` via `openpyxl`)

---

## Project Structure

```text
open_elective_portal/
├── app.py                  # Flask application factory & blueprint registration
├── config.py               # Development / Production / Testing configuration
├── db.py                   # MySQL connection pool & transaction manager
├── seed.py                 # Creates schema + seeded Admin, Faculty & Student accounts
├── schema.sql              # Normalized 9-table MySQL schema + AY 2026-27 seed data
├── requirements.txt        # Python dependencies
├── .env                    # Environment configuration (local dev)
├── .env.example            # Template for environment variables
├── routes/
│   ├── auth.py             # Login, Student Registration, Profile, Secure Logout
│   ├── student.py          # Student Dashboard, Elective Selection, Printable Slip
│   ├── admin.py            # Admin Dashboard, Depts, Electives, Matrix, Audit, Exports
│   └── faculty.py          # Faculty Allocation Dashboard & Exports
├── services/
│   └── elective_service.py # Transactional business rules & row-locked seat allocation
├── utils/
│   ├── decorators.py       # Session loader & Role-Based Access Control (RBAC)
│   ├── exporters.py        # Safe CSV & styled Excel (.xlsx) builders
│   └── validators.py       # Server-side input & selection window validation
├── templates/              # Bootstrap 5 Jinja2 templates
├── static/                 # CSS, JS, SVG assets
└── tests/                  # Automated unit & route tests
```

---

## Installation & Setup (Windows / XAMPP / MySQL)

### 1. Start MySQL
If using **XAMPP**:
1. Open **XAMPP Control Panel**.
2. Click **Start** next to **MySQL** (default port `3306`, user `root`, empty password).

*(If using standalone MySQL Server, ensure the MySQL service is running and update `MYSQL_USER` / `MYSQL_PASSWORD` in `.env`.)*

### 2. Create a Python Virtual Environment & Install Dependencies
Open PowerShell or Command Prompt inside `open_elective_portal`:

```powershell
cd d:\open-elective\open_elective_portal
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure `.env`
Verify `.env` matches your MySQL credentials:

```env
FLASK_ENV=development
SECRET_KEY=replace-with-a-strong-random-secret
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=
MYSQL_DATABASE=open_elective_db
```

### 4. Initialize the Database & Seed Starter Accounts
Run `seed.py` (it executes `schema.sql`, creates all 9 normalized tables, inserts AY 2026-27 departments/electives/81-cell eligibility matrix, and creates starter accounts with hashed passwords):

```powershell
python seed.py
```

### 5. Run the Flask Application

```powershell
python app.py
```

Open your browser to: **http://127.0.0.1:5000**

---

## Starter Login Credentials (Created by `seed.py`)

| Role | Email / Roll Number | Password |
|---|---|---|
| **Admin** | `admin@college.edu` | `Admin@1234` |
| **Faculty (CSE)** | `faculty.cse@college.edu` | `Faculty@1234` |
| **Faculty (AIDS)** | `faculty.aids@college.edu` | `Faculty@1234` |
| **Student (CSE)** | `2026CSE001` (or `aarav.cse@student.edu`) | `Student@1234` |
| **Student (AIDS)** | `2026AIDS002` | `Student@1234` |
| **Student (Chem)** | `2026CHEM003` | `Student@1234` |

---

## Running Tests

```powershell
pytest -v
```

---

## Publishing / Production Deployment

Before publishing for real student record collection:
1. Set `FLASK_ENV=production` and generate a strong random `SECRET_KEY`.
2. Change the seeded `Admin@1234`, `Faculty@1234`, and `Student@1234` passwords.
3. Confirm the selection window dates on the **Admin Dashboard**.

### Option 1: Windows Server / College LAN (Waitress)
If publishing over plain HTTP on a college LAN, set `SESSION_COOKIE_SECURE=false` and `TRUST_PROXY=false` in `.env`, then run:

```powershell
.\run_prod.ps1
```

This starts `waitress-serve` on `0.0.0.0:5000` (with 8 threads) and prints the network URL to share.

If publishing publicly over HTTPS via **Cloudflare Tunnel**, keep `SESSION_COOKIE_SECURE=true` and `TRUST_PROXY=true`, run `.\run_prod.ps1 -BindHost 127.0.0.1`, and start `cloudflared tunnel --url http://127.0.0.1:5000`.

### Option 2: Cloud Hosting (Render / Railway + Managed MySQL)
1. Push the repository (`.gitignore` already excludes `.env` and `.venv/`).
2. Configure environment variables (`FLASK_ENV=production`, `SECRET_KEY`, `SESSION_COOKIE_SECURE=true`, `TRUST_PROXY=true`, and `MYSQL_*`).
3. `Procfile` automatically starts Gunicorn (`web: gunicorn wsgi:application --workers 4 --threads 4 --bind 0.0.0.0:$PORT`).
4. Run `python seed.py` once after connecting the database.

### Option 3: PythonAnywhere
1. Clone/upload `open_elective_portal`, install `requirements.txt` in a virtualenv, and configure MySQL in `.env`.
2. Run `python seed.py` once in the Bash console.
3. Point the WSGI configuration file to `wsgi.py` (`from wsgi import application`).

