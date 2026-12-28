import os
import json
import sqlite3
from functools import wraps
from datetime import datetime

from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, abort
)
from werkzeug.security import generate_password_hash, check_password_hash


app = Flask(__name__)
app.secret_key = os.environ.get(
    "SECRET_KEY", "skillmap-ai-development-secret-key"
)

DATABASE = os.path.join(app.root_path, "skillmap.db")


# ---------------- DATABASE ----------------

def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    db = get_db()

    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS profiles (
            user_id INTEGER PRIMARY KEY,
            college TEXT DEFAULT '',
            degree TEXT DEFAULT '',
            branch TEXT DEFAULT '',
            year TEXT DEFAULT '',
            interests TEXT DEFAULT '',
            skills TEXT DEFAULT '',
            goal TEXT DEFAULT '',
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS assessments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            career TEXT NOT NULL,
            score INTEGER NOT NULL,
            answers TEXT NOT NULL,
            category_scores TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS roadmap_progress (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            career TEXT NOT NULL,
            task TEXT NOT NULL,
            completed INTEGER DEFAULT 0,
            UNIQUE(user_id, career, task)
        )
    """)

    db.commit()
    db.close()


# ---------------- CAREER DATA ----------------

CAREERS = {
    "software-developer": {
        "name": "Software Developer",
        "icon": "💻",
        "description": "Design, develop and maintain software applications.",
        "skills": ["Programming", "Problem Solving", "Database", "Web Development"],
        "weights": {
            "Programming": 3,
            "Problem Solving": 3,
            "Database": 2,
            "Web Development": 2
        },
        "roadmap": [
            ("Programming Fundamentals", "Learn Python or C++ fundamentals."),
            ("Data Structures", "Study arrays, strings, stacks, queues and trees."),
            ("Problem Solving", "Practise logical thinking and algorithms."),
            ("Database Management", "Learn SQL and database concepts."),
            ("Development Project", "Build a complete software application."),
            ("Portfolio", "Document your projects and prepare your resume.")
        ]
    },

    "data-scientist": {
        "name": "Data Scientist",
        "icon": "📊",
        "description": "Analyse data and develop insights using statistics and machine learning.",
        "skills": ["Programming", "Statistics", "Data Analysis", "Machine Learning"],
        "weights": {
            "Programming": 2,
            "Statistics": 3,
            "Data Analysis": 3,
            "Machine Learning": 3
        },
        "roadmap": [
            ("Python", "Learn Python, NumPy and Pandas."),
            ("Statistics", "Study probability, distributions and statistical analysis."),
            ("Data Visualisation", "Learn Matplotlib and Seaborn."),
            ("Machine Learning", "Understand regression, classification and clustering."),
            ("Real Dataset Project", "Complete a data science project."),
            ("Portfolio", "Publish your projects and document your learning.")
        ]
    },

    "ai-ml-engineer": {
        "name": "AI/ML Engineer",
        "icon": "🤖",
        "description": "Develop intelligent systems using artificial intelligence and machine learning.",
        "skills": ["Programming", "Mathematics", "Machine Learning", "Problem Solving"],
        "weights": {
            "Programming": 3,
            "Mathematics": 2,
            "Machine Learning": 3,
            "Problem Solving": 2
        },
        "roadmap": [
            ("Python Fundamentals", "Build a strong foundation in Python."),
            ("Mathematics", "Study linear algebra, probability and calculus basics."),
            ("Data Handling", "Learn Pandas and NumPy."),
            ("Machine Learning", "Study supervised and unsupervised learning."),
            ("AI Project", "Build a beginner-friendly AI application."),
            ("Portfolio", "Document your projects and skills.")
        ]
    },

    "web-developer": {
        "name": "Web Developer",
        "icon": "🌐",
        "description": "Create interactive and responsive websites and web applications.",
        "skills": ["HTML/CSS", "JavaScript", "Programming", "Database"],
        "weights": {
            "HTML/CSS": 3,
            "JavaScript": 3,
            "Programming": 2,
            "Database": 2
        },
        "roadmap": [
            ("HTML", "Learn webpage structure and semantic HTML."),
            ("CSS", "Learn layouts, styling and responsive design."),
            ("JavaScript", "Learn DOM manipulation and programming."),
            ("Backend", "Understand Flask or another backend framework."),
            ("Database", "Learn SQL and database integration."),
            ("Web Project", "Build and deploy a complete website.")
        ]
    },

    "ui-ux-designer": {
        "name": "UI/UX Designer",
        "icon": "🎨",
        "description": "Design user-friendly digital experiences and interfaces.",
        "skills": ["Creativity", "Design Thinking", "Communication", "Problem Solving"],
        "weights": {
            "Creativity": 3,
            "Design Thinking": 3,
            "Communication": 2,
            "Problem Solving": 2
        },
        "roadmap": [
            ("Design Fundamentals", "Learn colour, typography and visual hierarchy."),
            ("User Research", "Understand user needs and behaviour."),
            ("Wireframing", "Create basic layouts and user flows."),
            ("Figma", "Learn interface design using Figma."),
            ("Prototype", "Create an interactive prototype."),
            ("Portfolio", "Showcase your design projects.")
        ]
    }
}


# ---------------- ASSESSMENT QUESTIONS ----------------

QUESTIONS = [
    {
        "question": "How comfortable are you with programming?",
        "category": "Programming",
        "options": [
            ("I am a beginner", 1),
            ("I know basic concepts", 2),
            ("I can write programs independently", 3),
            ("I can build complex programs", 4)
        ]
    },
    {
        "question": "How do you approach a difficult problem?",
        "category": "Problem Solving",
        "options": [
            ("I need guidance", 1),
            ("I try different approaches", 2),
            ("I break it into smaller problems", 3),
            ("I analyse and solve it independently", 4)
        ]
    },
    {
        "question": "How comfortable are you with mathematics?",
        "category": "Mathematics",
        "options": [
            ("Not very comfortable", 1),
            ("I understand basic concepts", 2),
            ("I am fairly comfortable", 3),
            ("I enjoy solving mathematical problems", 4)
        ]
    },
    {
        "question": "How comfortable are you with statistics?",
        "category": "Statistics",
        "options": [
            ("I am new to it", 1),
            ("I know basic concepts", 2),
            ("I can solve statistical problems", 3),
            ("I can interpret statistical results", 4)
        ]
    },
    {
        "question": "How interested are you in analysing data?",
        "category": "Data Analysis",
        "options": [
            ("Not interested yet", 1),
            ("Slightly interested", 2),
            ("I enjoy finding patterns", 3),
            ("I love analysing data", 4)
        ]
    },
    {
        "question": "How familiar are you with machine learning?",
        "category": "Machine Learning",
        "options": [
            ("I have not explored it", 1),
            ("I know the basic idea", 2),
            ("I understand some algorithms", 3),
            ("I have built ML projects", 4)
        ]
    },
    {
        "question": "How comfortable are you with HTML and CSS?",
        "category": "HTML/CSS",
        "options": [
            ("I have not learned them", 1),
            ("I know the basics", 2),
            ("I can create webpages", 3),
            ("I can create responsive websites", 4)
        ]
    },
    {
        "question": "How comfortable are you with JavaScript?",
        "category": "JavaScript",
        "options": [
            ("I am a beginner", 1),
            ("I know basic syntax", 2),
            ("I understand DOM and events", 3),
            ("I can build interactive applications", 4)
        ]
    },
    {
        "question": "How familiar are you with databases?",
        "category": "Database",
        "options": [
            ("I have not learned databases", 1),
            ("I know basic concepts", 2),
            ("I can write SQL queries", 3),
            ("I can design and manage databases", 4)
        ]
    },
    {
        "question": "How creative are you when working on projects?",
        "category": "Creativity",
        "options": [
            ("I prefer following instructions", 1),
            ("I sometimes suggest ideas", 2),
            ("I regularly think of new ideas", 3),
            ("I enjoy creating original solutions", 4)
        ]
    },
    {
        "question": "How do you feel about designing user experiences?",
        "category": "Design Thinking",
        "options": [
            ("I have not explored it", 1),
            ("I notice basic design elements", 2),
            ("I think about user convenience", 3),
            ("I enjoy planning user experiences", 4)
        ]
    },
    {
        "question": "How comfortable are you communicating your ideas?",
        "category": "Communication",
        "options": [
            ("I need more practice", 1),
            ("I can explain simple ideas", 2),
            ("I communicate clearly", 3),
            ("I confidently present my ideas", 4)
        ]
    },
    {
        "question": "How do you approach learning a new technology?",
        "category": "Programming",
        "options": [
            ("I find it difficult to start", 1),
            ("I follow tutorials", 2),
            ("I practise independently", 3),
            ("I experiment and build projects", 4)
        ]
    },
    {
        "question": "How interested are you in solving technical challenges?",
        "category": "Problem Solving",
        "options": [
            ("Not very interested", 1),
            ("Sometimes interested", 2),
            ("I enjoy challenges", 3),
            ("I actively seek challenges", 4)
        ]
    },
    {
        "question": "How would you rate your ability to learn independently?",
        "category": "Communication",
        "options": [
            ("I need regular guidance", 1),
            ("I learn with some support", 2),
            ("I can learn independently", 3),
            ("I regularly explore topics myself", 4)
        ]
    }
]


# ---------------- LOGIN PROTECTION ----------------

def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login to continue.", "warning")
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


def get_current_user():
    if "user_id" not in session:
        return None

    db = get_db()
    user = db.execute(
        "SELECT * FROM users WHERE id = ?",
        (session["user_id"],)
    ).fetchone()
    db.close()
    return user


# ---------------- BASIC ROUTES ----------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or len(password) < 8:
            flash("Please complete all fields. Password must have at least 8 characters.", "danger")
            return render_template("register.html")

        db = get_db()

        try:
            cursor = db.execute("""
                INSERT INTO users (name, email, password, created_at)
                VALUES (?, ?, ?, ?)
            """, (
                name,
                email,
                generate_password_hash(password),
                datetime.now().isoformat()
            ))

            user_id = cursor.lastrowid

            db.execute(
                "INSERT INTO profiles (user_id) VALUES (?)",
                (user_id,)
            )

            db.commit()
            session["user_id"] = user_id
            flash("Account created successfully!", "success")
            return redirect(url_for("dashboard"))

        except sqlite3.IntegrityError:
            flash("This email is already registered.", "danger")

        finally:
            db.close()

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()
        db.close()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            flash("Welcome back!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
@login_required
def dashboard():
    user = get_current_user()
    db = get_db()

    profile = db.execute(
        "SELECT * FROM profiles WHERE user_id = ?",
        (user["id"],)
    ).fetchone()

    assessments = db.execute("""
        SELECT * FROM assessments
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 5
    """, (user["id"],)).fetchall()

    total = db.execute(
        "SELECT COUNT(*) FROM assessments WHERE user_id = ?",
        (user["id"],)
    ).fetchone()[0]

    completed = db.execute(
        "SELECT COUNT(*) FROM roadmap_progress WHERE user_id = ? AND completed = 1",
        (user["id"],)
    ).fetchone()[0]

    db.close()

    recommendations = recommend_careers(profile)

    return render_template(
        "dashboard.html",
        user=user,
        profile=profile,
        assessments=assessments,
        total=total,
        completed=completed,
        recommendations=recommendations
    )


# ---------------- PROFILE ----------------

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = get_current_user()
    db = get_db()

    if request.method == "POST":
        db.execute("""
            UPDATE profiles
            SET college = ?, degree = ?, branch = ?,
                year = ?, interests = ?, skills = ?, goal = ?
            WHERE user_id = ?
        """, (
            request.form.get("college", "").strip(),
            request.form.get("degree", "").strip(),
            request.form.get("branch", "").strip(),
            request.form.get("year", "").strip(),
            request.form.get("interests", "").strip(),
            request.form.get("skills", "").strip(),
            request.form.get("goal", "").strip(),
            user["id"]
        ))

        db.commit()
        flash("Profile updated successfully!", "success")
        db.close()
        return redirect(url_for("profile"))

    profile_data = db.execute(
        "SELECT * FROM profiles WHERE user_id = ?",
        (user["id"],)
    ).fetchone()

    db.close()

    return render_template(
        "profile.html",
        user=user,
        profile=profile_data
    )


# ---------------- CAREER RECOMMENDATIONS ----------------

def recommend_careers(profile):
    interests = (profile["interests"] or "").lower() if profile else ""
    recommendations = []

    keywords = {
        "software-developer": ["software", "coding", "programming"],
        "data-scientist": ["data", "statistics", "analysis"],
        "ai-ml-engineer": ["ai", "machine learning", "artificial intelligence"],
        "web-developer": ["web", "website", "frontend", "backend"],
        "ui-ux-designer": ["design", "creative", "ui", "ux"]
    }

    for slug, career in CAREERS.items():
        matches = sum(word in interests for word in keywords[slug])
        recommendations.append({
            "slug": slug,
            "career": career,
            "match": matches
        })

    recommendations.sort(key=lambda x: x["match"], reverse=True)

    return recommendations


@app.route("/careers")
@login_required
def careers():
    profile_data = get_profile_data(session["user_id"])
    recommendations = recommend_careers(profile_data)

    return render_template(
        "careers.html",
        careers=CAREERS,
        recommendations=recommendations
    )


def get_profile_data(user_id):
    db = get_db()
    profile_data = db.execute(
        "SELECT * FROM profiles WHERE user_id = ?",
        (user_id,)
    ).fetchone()
    db.close()
    return profile_data


@app.route("/career/<slug>")
@login_required
def career_result(slug):
    career = CAREERS.get(slug)

    if not career:
        abort(404)

    profile_data = get_profile_data(session["user_id"])

    return render_template(
        "career_result.html",
        career=career,
        slug=slug,
        profile=profile_data
    )


# ---------------- ASSESSMENT ----------------

@app.route("/assessment/<slug>", methods=["GET", "POST"])
@login_required
def assessment(slug):
    career = CAREERS.get(slug)

    if not career:
        abort(404)

    if request.method == "POST":
        category_totals = {}
        category_counts = {}
        answers = {}

        for index, question in enumerate(QUESTIONS):
            answer = request.form.get(f"q{index}")

            if answer not in ["1", "2", "3", "4"]:
                flash("Please answer every question.", "warning")
                return redirect(url_for("assessment", slug=slug))

            score = int(answer)
            category = question["category"]

            category_totals[category] = category_totals.get(category, 0) + score
            category_counts[category] = category_counts.get(category, 0) + 1
            answers[f"q{index}"] = score

        category_scores = {
            category: round(
                category_totals[category] / category_counts[category] * 25
            )
            for category in category_totals
        }

        weighted_total = 0
        maximum_total = 0

        for skill, weight in career["weights"].items():
            weighted_total += category_scores.get(skill, 25) * weight
            maximum_total += 100 * weight

        score = round(weighted_total / maximum_total * 100)

        db = get_db()

        cursor = db.execute("""
            INSERT INTO assessments
            (user_id, career, score, answers, category_scores, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            session["user_id"],
            slug,
            score,
            json.dumps(answers),
            json.dumps(category_scores),
            datetime.now().strftime("%d %b %Y, %I:%M %p")
        ))

        result_id = cursor.lastrowid
        db.commit()
        db.close()

        return redirect(url_for("assessment_result", result_id=result_id))

    # Career-specific adaptive question sequencing:
    # Questions matching the selected career's important skills appear first.
    weights = career["weights"]

    ordered_questions = sorted(
        enumerate(QUESTIONS),
        key=lambda item: weights.get(item[1]["category"], 0),
        reverse=True
    )

    return render_template(
        "assessment.html",
        career=career,
        slug=slug,
        questions=ordered_questions
    )


# ---------------- ASSESSMENT RESULT ----------------

@app.route("/assessment-result/<int:result_id>")
@login_required
def assessment_result(result_id):
    db = get_db()

    result = db.execute("""
        SELECT * FROM assessments
        WHERE id = ? AND user_id = ?
    """, (result_id, session["user_id"])).fetchone()

    db.close()

    if not result:
        abort(404)

    career = CAREERS[result["career"]]
    category_scores = json.loads(result["category_scores"])

    strengths = []
    improvements = []

    for skill in career["skills"]:
        value = category_scores.get(skill, 25)

        if value >= 65:
            strengths.append((skill, value))
        else:
            improvements.append((skill, value))

    return render_template(
        "assessment_result.html",
        result=result,
        career=career,
        category_scores=category_scores,
        strengths=strengths,
        improvements=improvements
    )


@app.route("/result/<int:result_id>")
@login_required
def result(result_id):
    return redirect(
        url_for("assessment_result", result_id=result_id)
    )


# ---------------- ROADMAP ----------------

@app.route("/roadmap/<slug>", methods=["GET", "POST"])
@login_required
def roadmap(slug):
    career = CAREERS.get(slug)

    if not career:
        abort(404)

    user_id = session["user_id"]
    db = get_db()

    if request.method == "POST":
        task = request.form.get("task", "")
        completed = 1 if request.form.get("completed") == "1" else 0

        valid_tasks = [item[0] for item in career["roadmap"]]

        if task in valid_tasks:
            db.execute("""
                INSERT INTO roadmap_progress
                (user_id, career, task, completed)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, career, task)
                DO UPDATE SET completed = excluded.completed
            """, (user_id, slug, task, completed))

            db.commit()

        db.close()
        return redirect(url_for("roadmap", slug=slug))

    progress_rows = db.execute("""
        SELECT task, completed FROM roadmap_progress
        WHERE user_id = ? AND career = ?
    """, (user_id, slug)).fetchall()

    progress = {row["task"]: row["completed"] for row in progress_rows}

    total = len(career["roadmap"])
    completed_count = sum(progress.values())
    percentage = round(completed_count / total * 100)

    db.close()

    return render_template(
        "roadmap.html",
        career=career,
        slug=slug,
        progress=progress,
        percentage=percentage,
        completed_count=completed_count,
        total=total
    )


# ---------------- HISTORY ----------------

@app.route("/history")
@login_required
def history():
    db = get_db()

    records = db.execute("""
        SELECT * FROM assessments
        WHERE user_id = ?
        ORDER BY id DESC
    """, (session["user_id"],)).fetchall()

    db.close()

    return render_template(
        "history.html",
        records=records,
        careers=CAREERS
    )


# ---------------- MENTOR ----------------

@app.route("/mentor", methods=["GET", "POST"])
@login_required
def mentor():

    chat_history = session.get("mentor_chat", [])

    if request.method == "POST":

        question = request.form.get("question", "").strip()

        if question:

            response = mentor_response(question)

            chat_history.append({
                "question": question,
                "response": response
            })

            session["mentor_chat"] = chat_history

    return render_template(
        "mentor.html",
        chat_history=session.get("mentor_chat", [])
    )

# ---------------- AI MENTOR RESPONSE ----------------


def mentor_response(question):

    question = question.lower().strip()

    # Identify actual greeting words
    words = [
        word.strip(".,!?;:")
        for word in question.split()
    ]

    if any(word in words for word in ["hello", "hi", "hey"]):

        return "Hello! Welcome to SKILLMAP AI. Tell me what you want to learn or which career you are exploring."

    # Career guidance
    elif any(word in question for word in [
        "career", "career path", "which field",
        "which path", "confused about career"
    ]):

        return (
            "Based on your knowledge of basic Python, C++, "
            "and DSA, you already have a useful programming foundation!\n\n"

            "Here are some career paths you can explore:\n\n"

            "1. Software Development: Good if you enjoy programming, "
            "problem-solving and building applications.\n\n"

            "2. Data Science: Good if you enjoy Python, statistics, "
            "analysing data and finding patterns.\n\n"

            "3. AI and Machine Learning: Good if you enjoy Python, "
            "mathematics and developing intelligent applications.\n\n"

            "4. Web Development: Good if you enjoy creating websites "
            "and interactive applications.\n\n"

            "My suggestion: Explore all four before choosing. "
            "Your current skills do not restrict you to one career.\n\n"

            "To guide you better, tell me: Do you enjoy mathematics "
            "and analysing data, or do you prefer building applications "
            "and solving coding problems?"
        )

    elif "python" in question:

        return (
            "Python is a versatile programming language used in "
            "Data Science, AI, Machine Learning and web development. "
            "Start by strengthening variables, loops, functions, "
            "lists, dictionaries and object-oriented programming. "
            "Then build small projects."
        )

    elif "data science" in question:

        return (
            "Data Science combines programming, statistics and data analysis. "
            "Learn Python, NumPy, Pandas, data visualisation, statistics "
            "and Machine Learning. Build projects using real datasets."
        )

    elif "machine learning" in question or "ml" in words:

        return (
            "Start with Python, mathematics and statistics. "
            "Then learn regression, classification, decision trees "
            "and model evaluation using scikit-learn."
        )

    elif "web development" in question or "website" in question:

        return (
            "Start with HTML, CSS and JavaScript. Then learn backend "
            "development using Flask and database management using SQL. "
            "Build and deploy a complete website."
        )

    elif "project" in question:

        return (
            "Some beginner project ideas include a student management "
            "system, weather application, expense tracker and "
            "data analysis dashboard. Choose one and build it step by step."
        )

    elif "resume" in question:

        return (
            "Include your education, technical skills, projects, "
            "certifications and achievements. Explain your projects "
            "clearly and highlight the technologies you used."
        )

    elif "interview" in question:

        return (
            "Prepare programming fundamentals, DSA, OOP, DBMS, "
            "operating systems and your project explanations. "
            "Practise explaining your solutions."
        )

    elif "roadmap" in question:

        return (
            "Choose a career, identify its required skills, "
            "divide them into learning milestones and build projects "
            "to practise each skill."
        )

    elif "thank" in question:

        return "You're welcome! Keep exploring and learning. Feel free to ask another question."

    else:

        return (
            "I can help you explore careers, programming, Data Science, "
            "AI, Machine Learning, web development, projects and "
            "interview preparation. Could you rephrase your question "
            "so I can guide you better?"
        )



# ---------------- START APPLICATION ----------------

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
