# SKILLMAP AI

## About the Project

SKILLMAP AI is a Flask-based career exploration and skill development platform. It helps students and learners explore technology career paths, evaluate their skills through career-specific assessments, receive tailored career recommendations, track personalized learning roadmaps, and consult a lightweight rule-based AI Mentor.

## Main Features

1. **User Registration, Login & Session Protection** — Salted password hashing via Werkzeug, CSRF-protected forms and `POST` logout, HTTP security headers, and stale-session validation.
2. **Student Profile Management** — Store academic details, career interests, current skills, and career goals.
3. **5 Supported Career Paths** — Explore role descriptions, required skills, and structured learning roadmaps.
4. **Career-Specific Skill Assessments** — 10 tailored questions per career aligned with each career's skill categories and scoring weights, with adaptive question ordering, sticky progress tracking, and inline validation.
5. **Weighted Scoring & Skill Gap Analysis** — Automatic weighted score calculation, per-category skill bars, strengths (`>= 65%`), and areas to improve (`< 65%`).
6. **Personalized Career Recommendations** — Word-boundary keyword matching across profile `interests`, `skills`, `branch`, and `goal`, combined with assessment scores and brief match explanations.
7. **Personalized Learning Roadmaps** — Milestones linked to weaker assessment categories (`< 65%`) are prioritized at the top while keeping all milestones intact, with AJAX (`fetch`) milestone progress persistence.
8. **Assessment History** — View past assessments and revisit reports safely.
9. **Personalized AI Mentor** — Lightweight keyword-based guidance using the user's actual profile and latest assessment results, with PRG form handling, a 5-turn session history limit, and a CSRF-protected **Clear Chat** action (no external AI API required).

## Technologies Used

- **Backend:** Python, Flask, Werkzeug, Gunicorn
- **Database:** SQLite (`sqlite3`, `PRAGMA foreign_keys = ON`)
- **Frontend:** HTML5, Jinja2, CSS3, Vanilla JavaScript (`fetch`)
- **Testing:** Python `unittest`

## Supported Career Paths

| Slug | Career | Core Skills Assessed |
|---|---|---|
| `software-developer` | Software Developer | Programming, Problem Solving, Database, Web Development |
| `data-scientist` | Data Scientist | Programming, Statistics, Data Analysis, Machine Learning |
| `ai-ml-engineer` | AI/ML Engineer | Programming, Mathematics, Machine Learning, Problem Solving |
| `web-developer` | Web Developer | HTML/CSS, JavaScript, Programming, Database |
| `ui-ux-designer` | UI/UX Designer | Creativity, Design Thinking, Communication, Problem Solving |

## Project Folder Structure

```text
SKILLMAP-AI/
├── app.py                  # Flask application, routes, scoring, recommendations, mentor
├── requirements.txt        # Python dependencies (Flask, Werkzeug, gunicorn)
├── skillmap.db             # SQLite database
├── .gitignore              # Ignores __pycache__, venv, .env, logs, caches
├── static/
│   ├── script.js           # Client-side progress, AJAX roadmap updates, form UX
│   └── style.css           # Responsive styling and component layout
├── templates/
│   ├── 404.html / 500.html # Custom error pages
│   ├── base.html           # Shared navbar, flash alerts, font loading
│   ├── index.html          # Landing page
│   ├── register.html / login.html
│   ├── dashboard.html      # Stats, recommendations, recent assessments
│   ├── profile.html        # Student profile editor
│   ├── careers.html / career_result.html
│   ├── assessment.html / assessment_result.html
│   ├── roadmap.html        # Personalized milestone tracker
│   ├── history.html        # Assessment history table
│   └── mentor.html         # Rule-based AI Mentor interface
└── tests/
    ├── __init__.py
    └── test_app.py         # Automated unittest suite (isolated temporary DBs)
```

## Windows Local Installation

### Step 1: Create and Activate a Virtual Environment

Open PowerShell in the project root (`SKILLMAP-AI`) and run:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

If using Command Prompt (`cmd.exe`):

```cmd
python -m venv venv
venv\Scripts\activate.bat
```

### Step 2: Install Dependencies

```powershell
pip install -r requirements.txt
```

### Step 3: Configure Environment Variables (Optional Locally)

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | Random 64-char hex token generated at startup | Signs Flask session cookies. **Required** in production / multi-worker deployments so sessions persist across restarts and workers. |
| `FLASK_DEBUG` | `false` | Set to `true` (or `1` / `yes`) only for local development debugging. |
| `SESSION_COOKIE_SECURE` | `false` | Set to `true` when serving over HTTPS in production. |

Example in PowerShell:

```powershell
$env:SECRET_KEY = "replace-with-a-long-random-secret"
$env:FLASK_DEBUG = "false"
$env:SESSION_COOKIE_SECURE = "false"
```

### Step 4: Start the Application Locally

```powershell
python app.py
```

Visit `http://127.0.0.1:5000` in your browser.

## Database Initialization

SQLite (`skillmap.db`) stores `users`, `profiles`, `assessments`, and `roadmap_progress`.

- `init_db()` runs automatically once when `app.py` is imported or started, using `CREATE TABLE IF NOT EXISTS` so existing tables and data are preserved.
- It does **not** run on every HTTP request.
- Every connection enables `PRAGMA foreign_keys = ON`.

## Gunicorn Deployment (Linux / macOS / Containers)

`gunicorn` is included in `requirements.txt` for production WSGI hosting (Gunicorn does not run natively on Windows):

```bash
export SECRET_KEY="replace-with-a-long-random-secret"
export SESSION_COOKIE_SECURE="true"
gunicorn -w 2 -b 0.0.0.0:8000 app:app
```

Importing `app:app` automatically initializes a fresh database if `skillmap.db` does not exist yet. Set `SECRET_KEY` explicitly so all Gunicorn workers share the same session signing key.

## Automated Testing

Run the `unittest` suite using Python's built-in test runner (tests run against isolated temporary SQLite databases and do not modify `skillmap.db`):

```powershell
python -m unittest discover -s tests -v
```
