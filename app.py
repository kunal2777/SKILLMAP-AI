import os
import re
import json
import secrets
import sqlite3
from functools import wraps
from datetime import datetime

from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, abort, g, has_app_context, jsonify
)
from werkzeug.security import generate_password_hash, check_password_hash


app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("SESSION_COOKIE_SECURE", "false").lower() in ("1", "true", "yes")
)

DATABASE = os.path.join(app.root_path, "skillmap.db")
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_MENTOR_HISTORY = 5
MAX_MENTOR_QUESTION_LENGTH = 500
PROFILE_FIELD_LIMITS = {
    "college": ("College / University", 120),
    "degree": ("Degree", 120),
    "branch": ("Branch / Specialisation", 120),
    "year": ("Current Academic Year", 40),
    "interests": ("Career Interests", 500),
    "skills": ("Current Skills", 500),
    "goal": ("Future Career Goal", 500),
}


# ---------------- SECURITY & CSRF ----------------

def generate_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = generate_csrf_token


@app.before_request
def validate_csrf():
    if request.method == "POST":
        session_token = session.get("csrf_token")
        form_token = request.form.get("csrf_token")
        if (
            not session_token
            or not form_token
            or not secrets.compare_digest(session_token, form_token)
        ):
            abort(403)


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


# ---------------- DATABASE ----------------

def get_db():
    if has_app_context():
        if "db" not in g:
            g.db = sqlite3.connect(DATABASE)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
        return g.db

    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        if exception is not None:
            db.rollback()
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")

    try:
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
    finally:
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

CAREER_QUESTIONS = {
    "software-developer": [
        {
            "question": "How comfortable are you writing structured code in a language like Python, Java, or C++?",
            "category": "Programming",
            "options": [
                ("I am just getting started with syntax", 1),
                ("I can write small scripts using loops and functions", 2),
                ("I can build modular programs using classes and libraries", 3),
                ("I can architect and debug multi-file software applications", 4)
            ]
        },
        {
            "question": "How familiar are you with object-oriented programming (classes, inheritance, encapsulation)?",
            "category": "Programming",
            "options": [
                ("I have not learned it yet", 1),
                ("I understand the basic idea of classes and objects", 2),
                ("I use classes and methods in my projects", 3),
                ("I design clean object-oriented architectures regularly", 4)
            ]
        },
        {
            "question": "How comfortable are you using Git and debugging tools during development?",
            "category": "Programming",
            "options": [
                ("I rarely use version control or debuggers", 1),
                ("I know basic commit commands and print debugging", 2),
                ("I use branches and step-through debugging comfortably", 3),
                ("I manage workflows, resolve conflicts, and profile code", 4)
            ]
        },
        {
            "question": "How do you approach solving a complex coding problem?",
            "category": "Problem Solving",
            "options": [
                ("I usually need step-by-step guidance", 1),
                ("I try a few solutions until something works", 2),
                ("I break the problem into smaller parts and trace edge cases", 3),
                ("I systematically design and optimize the solution before coding", 4)
            ]
        },
        {
            "question": "How comfortable are you with data structures like arrays, stacks, queues, and hash maps?",
            "category": "Problem Solving",
            "options": [
                ("I am new to data structures", 1),
                ("I know how arrays and lists work", 2),
                ("I can choose and use common data structures in problems", 3),
                ("I can analyze time and space trade-offs across structures", 4)
            ]
        },
        {
            "question": "How do you handle unexpected bugs or failing test cases in your code?",
            "category": "Problem Solving",
            "options": [
                ("I feel stuck when errors appear", 1),
                ("I search for the error message and try quick fixes", 2),
                ("I isolate the failing component and test assumptions", 3),
                ("I write targeted tests and trace root causes methodically", 4)
            ]
        },
        {
            "question": "How familiar are you with relational databases and writing SQL queries?",
            "category": "Database",
            "options": [
                ("I have not worked with databases yet", 1),
                ("I know basic SELECT and INSERT statements", 2),
                ("I can write JOINs, filters, and aggregations", 3),
                ("I can design normalized schemas and optimize queries", 4)
            ]
        },
        {
            "question": "How comfortable are you connecting an application to persistent database storage?",
            "category": "Database",
            "options": [
                ("I have never connected code to a database", 1),
                ("I have followed a tutorial to save basic records", 2),
                ("I can implement full CRUD operations in an app", 3),
                ("I can manage migrations, transactions, and data integrity", 4)
            ]
        },
        {
            "question": "How familiar are you with how web applications communicate over HTTP and APIs?",
            "category": "Web Development",
            "options": [
                ("I do not know how client-server requests work", 1),
                ("I understand basic GET and POST requests", 2),
                ("I can build or consume REST endpoints in a project", 3),
                ("I design secure APIs with proper status codes and validation", 4)
            ]
        },
        {
            "question": "How comfortable are you building and connecting frontend views with backend routes?",
            "category": "Web Development",
            "options": [
                ("I have not built a web interface yet", 1),
                ("I can create simple HTML pages and basic forms", 2),
                ("I can connect templates, forms, and backend logic", 3),
                ("I can build and deploy full-stack web applications", 4)
            ]
        }
    ],

    "data-scientist": [
        {
            "question": "How comfortable are you using Python for data manipulation (lists, dictionaries, functions)?",
            "category": "Programming",
            "options": [
                ("I am a beginner in Python", 1),
                ("I know basic syntax and control flow", 2),
                ("I write clean Python scripts to automate tasks", 3),
                ("I build reusable data pipelines and modules in Python", 4)
            ]
        },
        {
            "question": "How familiar are you with libraries like NumPy and Pandas for handling tabular data?",
            "category": "Programming",
            "options": [
                ("I have not used NumPy or Pandas", 1),
                ("I can load a CSV file and inspect rows", 2),
                ("I can filter, group, merge, and transform DataFrames", 3),
                ("I optimize vectorized operations on large datasets", 4)
            ]
        },
        {
            "question": "How comfortable are you with descriptive statistics (mean, median, variance, standard deviation)?",
            "category": "Statistics",
            "options": [
                ("I am new to these concepts", 1),
                ("I know the definitions and basic formulas", 2),
                ("I use them to summarize and compare datasets", 3),
                ("I interpret distributions, spread, and skew accurately", 4)
            ]
        },
        {
            "question": "How familiar are you with probability distributions and hypothesis testing (p-values, confidence intervals)?",
            "category": "Statistics",
            "options": [
                ("I have not studied probability or hypothesis testing", 1),
                ("I know basic probability rules", 2),
                ("I can run basic t-tests or chi-square tests", 3),
                ("I design experiments and interpret statistical significance rigorously", 4)
            ]
        },
        {
            "question": "How well can you recognize correlation versus causation when interpreting data?",
            "category": "Statistics",
            "options": [
                ("I am unsure how they differ in practice", 1),
                ("I know they are different conceptually", 2),
                ("I check for confounding factors before drawing conclusions", 3),
                ("I apply controlled comparisons and domain checks consistently", 4)
            ]
        },
        {
            "question": "How comfortable are you cleaning messy datasets (missing values, duplicates, outliers)?",
            "category": "Data Analysis",
            "options": [
                ("I have only worked with clean sample data", 1),
                ("I can spot missing values in a table", 2),
                ("I apply appropriate imputation, filtering, and formatting", 3),
                ("I build repeatable data-cleaning workflows for real-world data", 4)
            ]
        },
        {
            "question": "How experienced are you with exploratory data analysis and visualization (Matplotlib, Seaborn)?",
            "category": "Data Analysis",
            "options": [
                ("I have not created data charts with code", 1),
                ("I can plot simple bar or line charts", 2),
                ("I choose suitable charts to uncover trends and anomalies", 3),
                ("I craft clear visual narratives that answer business questions", 4)
            ]
        },
        {
            "question": "How comfortably can you translate raw data findings into actionable insights?",
            "category": "Data Analysis",
            "options": [
                ("I find it difficult to interpret numerical patterns", 1),
                ("I can describe basic trends shown in a chart", 2),
                ("I connect patterns in data to practical recommendations", 3),
                ("I communicate data-driven decisions clearly to stakeholders", 4)
            ]
        },
        {
            "question": "How familiar are you with supervised machine learning models like linear regression and decision trees?",
            "category": "Machine Learning",
            "options": [
                ("I have not explored machine learning yet", 1),
                ("I understand the high-level goal of prediction", 2),
                ("I can train and test basic models with scikit-learn", 3),
                ("I tune features and compare multiple algorithms effectively", 4)
            ]
        },
        {
            "question": "How well do you understand model evaluation metrics (accuracy, precision, recall, RMSE) and overfitting?",
            "category": "Machine Learning",
            "options": [
                ("I am unfamiliar with evaluation metrics", 1),
                ("I know models should be tested on separate data", 2),
                ("I use train/test splits and select appropriate metrics", 3),
                ("I use cross-validation and regularization to prevent overfitting", 4)
            ]
        }
    ],

    "ai-ml-engineer": [
        {
            "question": "How comfortable are you writing modular, production-quality Python code?",
            "category": "Programming",
            "options": [
                ("I am still learning Python basics", 1),
                ("I can write small notebook scripts", 2),
                ("I structure reusable modules, classes, and pipelines", 3),
                ("I build tested, maintainable Python packages and services", 4)
            ]
        },
        {
            "question": "How familiar are you with ML/AI frameworks such as scikit-learn, PyTorch, or TensorFlow?",
            "category": "Programming",
            "options": [
                ("I have not used any ML frameworks", 1),
                ("I have run example notebooks", 2),
                ("I can implement and train models using an ML library", 3),
                ("I customize architectures, training loops, and inference pipelines", 4)
            ]
        },
        {
            "question": "How comfortable are you packaging an ML model into an API or deployable application?",
            "category": "Programming",
            "options": [
                ("I have only run models locally in notebooks", 1),
                ("I know models can be saved and loaded", 2),
                ("I can serve predictions through a basic Flask or REST endpoint", 3),
                ("I build reliable, scalable model-serving workflows", 4)
            ]
        },
        {
            "question": "How comfortable are you with linear algebra concepts like vectors, matrices, and dot products?",
            "category": "Mathematics",
            "options": [
                ("I need a refresher on vectors and matrices", 1),
                ("I understand basic vector and matrix operations", 2),
                ("I understand matrix multiplication and transformations in ML", 3),
                ("I can derive and implement vectorized equations confidently", 4)
            ]
        },
        {
            "question": "How familiar are you with calculus and optimization concepts like gradients and gradient descent?",
            "category": "Mathematics",
            "options": [
                ("I have not learned how derivatives apply to ML", 1),
                ("I know gradient descent minimizes a loss function", 2),
                ("I understand partial derivatives, learning rates, and convergence", 3),
                ("I analyze loss landscapes and optimization behavior in depth", 4)
            ]
        },
        {
            "question": "How familiar are you with core supervised and unsupervised machine learning algorithms?",
            "category": "Machine Learning",
            "options": [
                ("I am new to ML algorithms", 1),
                ("I know the difference between classification, regression, and clustering", 2),
                ("I can implement and compare several standard ML algorithms", 3),
                ("I select and adapt algorithms based on data and constraints", 4)
            ]
        },
        {
            "question": "How well do you understand neural networks, activation functions, and backpropagation?",
            "category": "Machine Learning",
            "options": [
                ("I have not studied neural networks yet", 1),
                ("I know what layers and neurons represent", 2),
                ("I can build and train basic neural networks", 3),
                ("I diagnose vanishing gradients, regularization, and tuning issues", 4)
            ]
        },
        {
            "question": "How comfortable are you with feature engineering, hyperparameter tuning, and model evaluation?",
            "category": "Machine Learning",
            "options": [
                ("I usually leave all parameters at defaults", 1),
                ("I know changing parameters affects model accuracy", 2),
                ("I run cross-validation and grid/random search", 3),
                ("I systematically engineer features and track experiments", 4)
            ]
        },
        {
            "question": "How do you diagnose a model that performs well on training data but poorly on unseen data?",
            "category": "Problem Solving",
            "options": [
                ("I am not sure how to debug model performance", 1),
                ("I recognize this as overfitting", 2),
                ("I inspect data leakage, regularization, and validation splits", 3),
                ("I perform error analysis and iteratively improve generalization", 4)
            ]
        },
        {
            "question": "How do you approach breaking down an open-ended real-world task into an AI solution?",
            "category": "Problem Solving",
            "options": [
                ("I prefer predefined exercises", 1),
                ("I look for a similar tutorial to adapt", 2),
                ("I define inputs, outputs, baseline models, and success metrics", 3),
                ("I design end-to-end pipelines balancing accuracy, latency, and cost", 4)
            ]
        }
    ],

    "web-developer": [
        {
            "question": "How comfortable are you writing semantic HTML5 (headings, forms, tables, accessibility tags)?",
            "category": "HTML/CSS",
            "options": [
                ("I am just starting to learn HTML", 1),
                ("I can structure simple pages with basic tags", 2),
                ("I use semantic tags and accessible form inputs properly", 3),
                ("I build clean, SEO- and accessibility-friendly markup consistently", 4)
            ]
        },
        {
            "question": "How comfortable are you creating page layouts with CSS Flexbox and CSS Grid?",
            "category": "HTML/CSS",
            "options": [
                ("I struggle to position elements on a page", 1),
                ("I can style colors, fonts, and basic spacing", 2),
                ("I use Flexbox and Grid to arrange multi-column layouts", 3),
                ("I build complex, maintainable layouts cleanly with modern CSS", 4)
            ]
        },
        {
            "question": "How familiar are you with responsive web design using media queries across mobile and desktop screens?",
            "category": "HTML/CSS",
            "options": [
                ("My pages only target one screen size", 1),
                ("I know what media queries are for", 2),
                ("I adapt navigation and grids for mobile and tablet viewports", 3),
                ("I design mobile-first interfaces that scale smoothly everywhere", 4)
            ]
        },
        {
            "question": "How comfortable are you with core JavaScript concepts (variables, functions, arrays, objects)?",
            "category": "JavaScript",
            "options": [
                ("I am a beginner in JavaScript", 1),
                ("I know basic syntax and simple functions", 2),
                ("I write clean logic using modern ES6+ features", 3),
                ("I structure modular client-side JavaScript applications", 4)
            ]
        },
        {
            "question": "How comfortable are you manipulating the DOM and handling user events in the browser?",
            "category": "JavaScript",
            "options": [
                ("I have not worked with the DOM yet", 1),
                ("I can select an element and change its text", 2),
                ("I handle form validation, clicks, and dynamic UI updates", 3),
                ("I build rich interactive components with clean event delegation", 4)
            ]
        },
        {
            "question": "How familiar are you with asynchronous JavaScript (fetch API, Promises, async/await)?",
            "category": "JavaScript",
            "options": [
                ("I have not used asynchronous requests", 1),
                ("I know browsers can load data without refreshing", 2),
                ("I use fetch with async/await to call JSON APIs", 3),
                ("I handle loading states, retries, and API errors gracefully", 4)
            ]
        },
        {
            "question": "How comfortable are you building backend routes, templates, and form handlers (e.g., with Flask)?",
            "category": "Programming",
            "options": [
                ("I have only worked on static frontend files", 1),
                ("I understand how routes map URLs to pages", 2),
                ("I can build dynamic routes, sessions, and server-side validation", 3),
                ("I design well-structured backend services with authentication and tests", 4)
            ]
        },
        {
            "question": "How comfortable are you debugging web issues across browser DevTools and server logs?",
            "category": "Programming",
            "options": [
                ("I find it hard to locate where a web bug comes from", 1),
                ("I check the browser console for error messages", 2),
                ("I inspect network requests, CSS styles, and server tracebacks", 3),
                ("I quickly trace full-stack bugs across frontend, network, and backend", 4)
            ]
        },
        {
            "question": "How familiar are you with storing and retrieving web application data using SQL databases?",
            "category": "Database",
            "options": [
                ("I have not connected a website to a database", 1),
                ("I know basic SQL table concepts", 2),
                ("I can write SQL queries for login, profiles, and records", 3),
                ("I design relational schemas with foreign keys and safe parameterized queries", 4)
            ]
        },
        {
            "question": "How well do you understand securing user data and managing sessions in database-backed web apps?",
            "category": "Database",
            "options": [
                ("I am new to web security and sessions", 1),
                ("I know passwords should not be stored in plain text", 2),
                ("I use password hashing, session checks, and input validation", 3),
                ("I prevent SQL injection, enforce access control, and protect user data", 4)
            ]
        }
    ],

    "ui-ux-designer": [
        {
            "question": "How comfortable are you applying visual hierarchy, contrast, and spacing to make interfaces easy to scan?",
            "category": "Creativity",
            "options": [
                ("I am new to visual layout principles", 1),
                ("I notice when a screen looks cluttered or unbalanced", 2),
                ("I use typography, spacing, and alignment deliberately", 3),
                ("I craft polished interfaces with clear visual hierarchy", 4)
            ]
        },
        {
            "question": "How comfortable are you choosing cohesive color palettes and typography pairings for digital products?",
            "category": "Creativity",
            "options": [
                ("I usually rely on default colors and fonts", 1),
                ("I pick colors that look appealing together", 2),
                ("I apply brand consistency, contrast ratios, and type scales", 3),
                ("I build reusable design systems with color and typography tokens", 4)
            ]
        },
        {
            "question": "How creative are you when exploring multiple layout concepts for a new screen or feature?",
            "category": "Creativity",
            "options": [
                ("I prefer copying one existing layout", 1),
                ("I occasionally adjust elements to try variations", 2),
                ("I sketch multiple layout alternatives before choosing one", 3),
                ("I generate original, user-centered concepts tailored to the problem", 4)
            ]
        },
        {
            "question": "How familiar are you with conducting user research (interviews, surveys, or persona creation)?",
            "category": "Design Thinking",
            "options": [
                ("I have not done user research yet", 1),
                ("I understand why learning about users matters", 2),
                ("I can prepare user questions and summarize pain points", 3),
                ("I synthesize research insights into actionable personas and journeys", 4)
            ]
        },
        {
            "question": "How comfortable are you creating wireframes and interactive prototypes (e.g., in Figma)?",
            "category": "Design Thinking",
            "options": [
                ("I have not used wireframing or design tools", 1),
                ("I can sketch basic screen boxes on paper or digitally", 2),
                ("I create low- and high-fidelity wireframes and clickable flows", 3),
                ("I build component-based interactive prototypes ready for testing", 4)
            ]
        },
        {
            "question": "How familiar are you with usability testing and accessibility guidelines (e.g., readable text, clear states)?",
            "category": "Design Thinking",
            "options": [
                ("I have not tested designs with users yet", 1),
                ("I check whether a screen looks clear to me", 2),
                ("I observe users completing tasks and check contrast and labels", 3),
                ("I run structured usability tests and iterate based on findings", 4)
            ]
        },
        {
            "question": "How clearly can you explain the reasoning behind your design decisions to developers or teammates?",
            "category": "Communication",
            "options": [
                ("I find it hard to justify why a design works", 1),
                ("I can describe what I changed on a screen", 2),
                ("I explain design choices in terms of user goals and clarity", 3),
                ("I present design rationale persuasively and collaborate smoothly with devs", 4)
            ]
        },
        {
            "question": "How do you handle critique and feedback on your interface designs?",
            "category": "Communication",
            "options": [
                ("I feel discouraged when designs are critiqued", 1),
                ("I make the exact edits someone asks for", 2),
                ("I ask clarifying questions to understand the underlying concern", 3),
                ("I facilitate constructive feedback and turn it into stronger iterations", 4)
            ]
        },
        {
            "question": "How do you approach simplifying a confusing multi-step user flow (such as onboarding or checkout)?",
            "category": "Problem Solving",
            "options": [
                ("I am unsure how to simplify complex flows", 1),
                ("I try removing a few fields or buttons", 2),
                ("I map each step to identify friction and unclear states", 3),
                ("I redesign information architecture and edge cases for effortless completion", 4)
            ]
        },
        {
            "question": "How do you balance user needs with technical or business constraints when designing a product?",
            "category": "Problem Solving",
            "options": [
                ("I design without considering constraints", 1),
                ("I adjust the design only after constraints block it", 2),
                ("I identify constraints early and explore practical compromises", 3),
                ("I deliver feasible solutions that satisfy both users and product goals", 4)
            ]
        }
    ]
}


# ---------------- LOGIN PROTECTION ----------------

def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login to continue.", "warning")
            return redirect(url_for("login"))

        if not get_current_user():
            session.clear()
            flash("Your session is no longer valid. Please login again.", "warning")
            return redirect(url_for("login"))

        return function(*args, **kwargs)
    return wrapper


def get_current_user():
    if "user_id" not in session:
        return None

    if has_app_context() and "current_user" in g:
        return g.current_user

    db = get_db()
    user = db.execute(
        "SELECT * FROM users WHERE id = ?",
        (session["user_id"],)
    ).fetchone()

    if has_app_context():
        g.current_user = user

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

        if not name or not email or not password.strip() or len(password) < 8:
            flash("Please complete all fields. Password must have at least 8 non-space characters.", "danger")
            return render_template("register.html")

        if len(name) > 100 or len(email) > 254 or len(password) > 128:
            flash("Input exceeds the maximum allowed length.", "danger")
            return render_template("register.html")

        if not EMAIL_REGEX.match(email):
            flash("Please enter a valid email address.", "danger")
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
            session.clear()
            session["user_id"] = user_id
            flash("Account created successfully!", "success")
            return redirect(url_for("dashboard"))

        except sqlite3.IntegrityError:
            flash("This email is already registered.", "danger")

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

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            flash("Welcome back!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "danger")

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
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

    all_assessments = db.execute("""
        SELECT id, career, score, category_scores, created_at FROM assessments
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user["id"],)).fetchall()

    total = len(all_assessments)

    completed = db.execute(
        "SELECT COUNT(*) FROM roadmap_progress WHERE user_id = ? AND completed = 1",
        (user["id"],)
    ).fetchone()[0]

    recommendations = recommend_careers(profile, all_assessments)

    latest_by_career = _latest_assessments_by_career(all_assessments)
    overall_skill_score = (
        round(
            sum(row["score"] for row in latest_by_career.values())
            / len(latest_by_career)
        )
        if latest_by_career
        else None
    )

    skill_totals = {}
    skill_counts = {}
    for row in latest_by_career.values():
        cat_scores = _safe_json_loads(row["category_scores"])
        for skill, val in cat_scores.items():
            if isinstance(val, (int, float)):
                skill_totals[skill] = skill_totals.get(skill, 0) + val
                skill_counts[skill] = skill_counts.get(skill, 0) + 1

    skill_radar_data = [
        {"label": skill, "value": round(skill_totals[skill] / skill_counts[skill])}
        for skill in skill_totals
    ]
    skill_radar_data.sort(key=lambda item: item["value"], reverse=True)
    dashboard_strengths = [item for item in skill_radar_data if item["value"] >= 65]
    dashboard_improvements = [item for item in skill_radar_data if item["value"] < 65]

    career_scores_chart = [
        {
            "slug": slug,
            "name": career["name"],
            "score": latest_by_career[slug]["score"] if slug in latest_by_career else None,
            "assessed": slug in latest_by_career,
        }
        for slug, career in CAREERS.items()
    ]

    roadmap_done_by_career = _roadmap_counts_by_career(db, user["id"])
    total_roadmap_tasks = sum(len(c.get("roadmap", [])) for c in CAREERS.values())
    completed_roadmap_tasks = sum(
        min(roadmap_done_by_career.get(slug, 0), len(c.get("roadmap", [])))
        for slug, c in CAREERS.items()
    )
    roadmap_completion_pct = (
        round(completed_roadmap_tasks / total_roadmap_tasks * 100)
        if total_roadmap_tasks > 0
        else 0
    )
    roadmap_summary = []
    for slug, career in CAREERS.items():
        c_total = len(career.get("roadmap", []))
        c_done = min(roadmap_done_by_career.get(slug, 0), c_total)
        roadmap_summary.append({
            "slug": slug,
            "name": career["name"],
            "icon": career["icon"],
            "completed": c_done,
            "total": c_total,
            "percentage": round(c_done / c_total * 100) if c_total > 0 else 0,
        })

    return render_template(
        "dashboard.html",
        user=user,
        profile=profile,
        assessments=assessments,
        careers=CAREERS,
        total=total,
        completed=completed,
        recommendations=recommendations,
        overall_skill_score=overall_skill_score,
        assessed_careers_count=len(latest_by_career),
        skill_radar_data=skill_radar_data,
        dashboard_strengths=dashboard_strengths,
        dashboard_improvements=dashboard_improvements,
        career_scores_chart=career_scores_chart,
        total_roadmap_tasks=total_roadmap_tasks,
        completed_roadmap_tasks=completed_roadmap_tasks,
        roadmap_completion_pct=roadmap_completion_pct,
        roadmap_summary=roadmap_summary,
    )


# ---------------- PROFILE ----------------

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = get_current_user()
    db = get_db()

    if request.method == "POST":
        values = {}
        for field, (label, max_length) in PROFILE_FIELD_LIMITS.items():
            value = request.form.get(field, "").strip()
            if len(value) > max_length:
                flash(f"{label} must be {max_length} characters or fewer.", "danger")
                return redirect(url_for("profile"))
            values[field] = value

        db.execute("""
            UPDATE profiles
            SET college = ?, degree = ?, branch = ?,
                year = ?, interests = ?, skills = ?, goal = ?
            WHERE user_id = ?
        """, (
            values["college"],
            values["degree"],
            values["branch"],
            values["year"],
            values["interests"],
            values["skills"],
            values["goal"],
            user["id"]
        ))

        db.commit()
        flash("Profile updated successfully!", "success")
        return redirect(url_for("profile"))

    profile_data = db.execute(
        "SELECT * FROM profiles WHERE user_id = ?",
        (user["id"],)
    ).fetchone()

    return render_template(
        "profile.html",
        user=user,
        profile=profile_data
    )


# ---------------- CAREER RECOMMENDATIONS ----------------

CAREER_KEYWORDS = {
    "software-developer": [
        "software", "coding", "programming", "python", "java", "c++",
        "dsa", "algorithms", "backend", "api", "sql", "database",
        "computer science", "cs", "software developer"
    ],
    "data-scientist": [
        "data", "data science", "data scientist", "statistics",
        "analysis", "analytics", "pandas", "numpy", "visualization",
        "visualisation", "sql", "python", "machine learning", "ml"
    ],
    "ai-ml-engineer": [
        "ai", "ml", "machine learning", "artificial intelligence",
        "deep learning", "neural", "pytorch", "tensorflow",
        "mathematics", "math", "python", "nlp", "computer vision"
    ],
    "web-developer": [
        "web", "website", "web development", "web developer",
        "frontend", "backend", "full stack", "html", "css",
        "javascript", "react", "flask", "django", "api", "sql"
    ],
    "ui-ux-designer": [
        "design", "ui", "ux", "figma", "wireframe", "prototype",
        "creative", "creativity", "user experience", "interface",
        "usability", "accessibility", "product design", "designer"
    ],
}

MILESTONE_SKILLS = {
    "software-developer": {
        "Programming Fundamentals": ["Programming"],
        "Data Structures": ["Problem Solving"],
        "Problem Solving": ["Problem Solving"],
        "Database Management": ["Database"],
        "Development Project": ["Web Development", "Programming"],
        "Portfolio": ["Programming", "Web Development"],
    },
    "data-scientist": {
        "Python": ["Programming"],
        "Statistics": ["Statistics"],
        "Data Visualisation": ["Data Analysis"],
        "Machine Learning": ["Machine Learning"],
        "Real Dataset Project": ["Data Analysis", "Machine Learning"],
        "Portfolio": ["Data Analysis", "Programming"],
    },
    "ai-ml-engineer": {
        "Python Fundamentals": ["Programming"],
        "Mathematics": ["Mathematics"],
        "Data Handling": ["Programming"],
        "Machine Learning": ["Machine Learning"],
        "AI Project": ["Machine Learning", "Problem Solving"],
        "Portfolio": ["Programming", "Machine Learning"],
    },
    "web-developer": {
        "HTML": ["HTML/CSS"],
        "CSS": ["HTML/CSS"],
        "JavaScript": ["JavaScript"],
        "Backend": ["Programming"],
        "Database": ["Database"],
        "Web Project": ["HTML/CSS", "JavaScript", "Programming"],
    },
    "ui-ux-designer": {
        "Design Fundamentals": ["Creativity"],
        "User Research": ["Design Thinking"],
        "Wireframing": ["Design Thinking", "Problem Solving"],
        "Figma": ["Creativity", "Design Thinking"],
        "Prototype": ["Design Thinking", "Problem Solving"],
        "Portfolio": ["Communication", "Creativity"],
    },
}


def _safe_json_loads(raw_text):
    try:
        data = json.loads(raw_text)
        return data if isinstance(data, dict) else {}
    except (TypeError, ValueError):
        return {}


def _latest_assessments_by_career(assessments):
    latest = {}
    for row in assessments or []:
        slug = row["career"]
        if slug in CAREERS and slug not in latest:
            latest[slug] = row
    return latest


def _roadmap_counts_by_career(db, user_id):
    rows = db.execute("""
        SELECT career, COUNT(*) AS done
        FROM roadmap_progress
        WHERE user_id = ? AND completed = 1
        GROUP BY career
    """, (user_id,)).fetchall()
    return {row["career"]: row["done"] for row in rows}


def _compute_skill_progress(slug, career, progress, category_scores):
    roadmap_items = career.get("roadmap", [])
    skill_map = MILESTONE_SKILLS.get(slug, {})
    skill_progress = []

    for skill in career.get("skills", []):
        linked_titles = [
            title for title, _ in roadmap_items
            if skill in skill_map.get(title, [])
        ]
        total_for_skill = len(linked_titles)
        done_for_skill = sum(1 for t in linked_titles if progress.get(t, 0))
        pct = round(done_for_skill / total_for_skill * 100) if total_for_skill > 0 else 0
        assessed_val = category_scores.get(skill)
        skill_progress.append({
            "skill": skill,
            "completed": done_for_skill,
            "total": total_for_skill,
            "percentage": pct,
            "assessment_score": assessed_val,
            "is_priority": assessed_val is not None and assessed_val < 65,
        })

    return skill_progress


def _normalize_text(text):
    tokens = re.findall(r"[a-z0-9\+\#]+", (text or "").lower())
    return f" {' '.join(tokens)} " if tokens else ""


def _matching_keywords(text, keywords):
    padded = _normalize_text(text)
    if not padded:
        return []
    return [kw for kw in keywords if f" {kw} " in padded]


def recommend_careers(profile, assessments=None):
    interests = (profile["interests"] or "") if profile else ""
    skills = (profile["skills"] or "") if profile else ""
    branch = (profile["branch"] or "") if profile else ""
    goal = (profile["goal"] or "") if profile else ""

    latest_assessments = {}
    if assessments:
        for row in assessments:
            slug = row["career"]
            if slug not in latest_assessments:
                latest_assessments[slug] = row["score"]

    recommendations = []

    for slug, career in CAREERS.items():
        keywords = CAREER_KEYWORDS.get(slug, [])
        field_sources = {
            "interests": _matching_keywords(interests, keywords),
            "skills": _matching_keywords(skills, keywords),
            "branch": _matching_keywords(branch, keywords),
            "goal": _matching_keywords(goal, keywords),
        }

        matched_terms = []
        matched_fields = []
        for field_name, terms in field_sources.items():
            if terms:
                matched_fields.append(field_name)
                for term in terms:
                    if term not in matched_terms:
                        matched_terms.append(term)

        profile_points = min(len(matched_terms) * 15, 70)
        if field_sources["goal"] and profile_points < 70:
            profile_points = min(profile_points + 10, 70)

        assessed_score = latest_assessments.get(slug)
        assessment_points = round(assessed_score * 0.3) if assessed_score is not None else 0
        match_score = min(100, profile_points + assessment_points)

        if match_score >= 60:
            match_label = "Strong Match"
        elif match_score >= 25:
            match_label = "Good Match"
        elif match_score > 0:
            match_label = "Partial Match"
        else:
            match_label = "Explore Path"

        reason_parts = []
        if matched_terms:
            preview = ", ".join(matched_terms[:3])
            fields_text = " & ".join(matched_fields[:2])
            reason_parts.append(f"Matches your {fields_text} ({preview})")
        if assessed_score is not None:
            reason_parts.append(f"Latest assessment score: {assessed_score}%")

        if reason_parts:
            reason = ". ".join(reason_parts) + "."
        else:
            reason = "Complete your profile or take an assessment to personalise this match."

        recommendations.append({
            "slug": slug,
            "career": career,
            "match": match_score,
            "match_score": match_score,
            "match_label": match_label,
            "reason": reason,
        })

    recommendations.sort(
        key=lambda x: (x["match_score"], latest_assessments.get(x["slug"], -1)),
        reverse=True,
    )

    return recommendations


@app.route("/careers")
@login_required
def careers():
    user_id = session["user_id"]
    profile_data = get_profile_data(user_id)
    db = get_db()
    user_assessments = db.execute("""
        SELECT id, career, score, category_scores, created_at FROM assessments
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user_id,)).fetchall()
    recommendations = recommend_careers(profile_data, user_assessments)
    rec_by_slug = {item["slug"]: item for item in recommendations}
    latest_by_career = _latest_assessments_by_career(user_assessments)
    roadmap_done = _roadmap_counts_by_career(db, user_id)

    comparison_rows = []
    for slug, career in CAREERS.items():
        rec = rec_by_slug.get(slug, {})
        latest = latest_by_career.get(slug)
        total_steps = len(career.get("roadmap", []))
        done_steps = min(roadmap_done.get(slug, 0), total_steps)
        comparison_rows.append({
            "slug": slug,
            "name": career["name"],
            "icon": career["icon"],
            "skills": career["skills"],
            "match_score": rec.get("match_score", 0),
            "match_label": rec.get("match_label", "Explore Path"),
            "reason": rec.get("reason", ""),
            "assessed": latest is not None,
            "assessment_score": latest["score"] if latest is not None else None,
            "result_id": latest["id"] if latest is not None else None,
            "assessed_at": latest["created_at"] if latest is not None else None,
            "roadmap_completed": done_steps,
            "roadmap_total": total_steps,
            "roadmap_pct": round(done_steps / total_steps * 100) if total_steps > 0 else 0,
        })

    comparison_chart_data = [
        {
            "slug": row["slug"],
            "name": row["name"],
            "score": row["assessment_score"],
            "assessed": row["assessed"],
            "match_score": row["match_score"],
        }
        for row in comparison_rows
    ]

    return render_template(
        "careers.html",
        careers=CAREERS,
        recommendations=recommendations,
        rec_by_slug=rec_by_slug,
        comparison_rows=comparison_rows,
        comparison_chart_data=comparison_chart_data,
        assessed_count=len(latest_by_career),
    )


def get_profile_data(user_id):
    db = get_db()
    return db.execute(
        "SELECT * FROM profiles WHERE user_id = ?",
        (user_id,)
    ).fetchone()


@app.route("/career/<slug>")
@login_required
def career_result(slug):
    career = CAREERS.get(slug)

    if not career:
        abort(404)

    user_id = session["user_id"]
    profile_data = get_profile_data(user_id)
    db = get_db()
    user_assessments = db.execute("""
        SELECT id, career, score, category_scores, created_at FROM assessments
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user_id,)).fetchall()
    recommendations = recommend_careers(profile_data, user_assessments)
    recommendation = next((r for r in recommendations if r["slug"] == slug), None)
    latest_assessment = next((a for a in user_assessments if a["career"] == slug), None)
    roadmap_done = min(
        _roadmap_counts_by_career(db, user_id).get(slug, 0),
        len(career.get("roadmap", [])),
    )
    roadmap_total = len(career.get("roadmap", []))

    return render_template(
        "career_result.html",
        career=career,
        slug=slug,
        profile=profile_data,
        recommendation=recommendation,
        latest_assessment=latest_assessment,
        roadmap_done=roadmap_done,
        roadmap_total=roadmap_total,
        roadmap_pct=round(roadmap_done / roadmap_total * 100) if roadmap_total > 0 else 0,
    )


# ---------------- ASSESSMENT ----------------

@app.route("/assessment/<slug>", methods=["GET", "POST"])
@login_required
def assessment(slug):
    career = CAREERS.get(slug)

    if not career:
        abort(404)

    career_questions = CAREER_QUESTIONS.get(slug, [])

    if request.method == "POST":
        category_totals = {}
        category_counts = {}
        answers = {}

        for index, question in enumerate(career_questions):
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

        return redirect(url_for("assessment_result", result_id=result_id))

    # Career-specific adaptive question sequencing:
    # Questions matching the selected career's important skills appear first.
    weights = career["weights"]

    ordered_questions = sorted(
        enumerate(career_questions),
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

    if not result:
        abort(404)

    career_slug = result["career"]
    try:
        category_scores = json.loads(result["category_scores"])
    except (TypeError, ValueError):
        category_scores = {}

    career = CAREERS.get(career_slug)
    career_exists = career is not None
    if not career:
        career = {
            "name": career_slug.replace("-", " ").title(),
            "icon": "📘",
            "description": "Archived assessment record.",
            "skills": list(category_scores.keys()),
            "weights": {},
            "roadmap": [],
        }

    strengths = []
    improvements = []
    radar_data = []
    bar_data = []
    skill_map = MILESTONE_SKILLS.get(career_slug, {})

    for skill in career["skills"]:
        value = category_scores.get(skill, 25)
        radar_data.append({"label": skill, "value": value})
        bar_data.append({
            "label": skill,
            "value": value,
            "weight": career.get("weights", {}).get(skill, 1),
            "status": "Strong" if value >= 65 else "Focus",
        })

        if value >= 65:
            strengths.append((skill, value))
        else:
            improvements.append((skill, value))

    overall_score = result["score"]
    if overall_score >= 80:
        readiness = {
            "label": "Career Ready",
            "tone": "strong",
            "summary": "Your assessed skills align strongly with this career's core requirements.",
        }
    elif overall_score >= 60:
        readiness = {
            "label": "Developing Strong Foundation",
            "tone": "good",
            "summary": "You have solid fundamentals with targeted opportunities to strengthen weaker categories.",
        }
    else:
        readiness = {
            "label": "Building Foundations",
            "tone": "building",
            "summary": "Focus on your priority improvement areas first and work through your personalized roadmap.",
        }

    score_recommendations = []
    for skill, value in sorted(improvements, key=lambda x: x[1]):
        related_steps = [
            title for title, _ in career.get("roadmap", [])
            if skill in skill_map.get(title, [])
        ]
        step_hint = f" Focus on roadmap step(s): {', '.join(related_steps)}." if related_steps else ""
        score_recommendations.append(
            f"Strengthen {skill} (currently {value}%): dedicate practice time to core exercises.{step_hint}"
        )
    if strengths and not improvements:
        top_skill, top_val = max(strengths, key=lambda x: x[1])
        score_recommendations.append(
            f"All assessed skills are strong (led by {top_skill} at {top_val}%). Build portfolio projects to demonstrate applied mastery."
        )
    elif strengths:
        top_skill, top_val = max(strengths, key=lambda x: x[1])
        score_recommendations.append(
            f"Leverage your strength in {top_skill} ({top_val}%) while building projects that pair it with your focus areas."
        )

    return render_template(
        "assessment_result.html",
        result=result,
        career=career,
        career_exists=career_exists,
        category_scores=category_scores,
        strengths=strengths,
        improvements=improvements,
        readiness=readiness,
        radar_data=radar_data,
        bar_data=bar_data,
        score_recommendations=score_recommendations,
    )


@app.route("/result/<int:result_id>")
@login_required
def result(result_id):
    return redirect(
        url_for("assessment_result", result_id=result_id)
    )


# ---------------- ROADMAP ----------------

def personalize_roadmap(slug, career, category_scores):
    roadmap_items = career.get("roadmap", [])
    skill_map = MILESTONE_SKILLS.get(slug, {})
    personalized = []

    for index, (title, description) in enumerate(roadmap_items):
        mapped_skills = skill_map.get(title, [])
        scored = [
            (skill, category_scores[skill])
            for skill in mapped_skills
            if skill in category_scores
        ]
        weak_skills = [skill for skill, val in scored if val < 65]
        min_score = min((val for _, val in scored), default=100)
        is_priority = len(weak_skills) > 0

        personalized.append({
            "title": title,
            "description": description,
            "mapped_skills": mapped_skills,
            "weak_skills": weak_skills,
            "is_priority": is_priority,
            "_sort_key": (0 if is_priority else 1, min_score, index),
        })

    if category_scores:
        personalized.sort(key=lambda item: item["_sort_key"])

    for item in personalized:
        item.pop("_sort_key", None)

    return personalized


@app.route("/roadmap/<slug>", methods=["GET", "POST"])
@login_required
def roadmap(slug):
    career = CAREERS.get(slug)

    if not career:
        abort(404)

    user_id = session["user_id"]
    db = get_db()
    roadmap_items = career.get("roadmap", [])

    if request.method == "POST":
        task = request.form.get("task", "")
        completed = 1 if request.form.get("completed") == "1" else 0

        valid_tasks = [item[0] for item in roadmap_items]
        is_ajax = (
            request.headers.get("X-Requested-With") == "fetch"
            or "application/json" in request.headers.get("Accept", "")
        )

        if task in valid_tasks:
            db.execute("""
                INSERT INTO roadmap_progress
                (user_id, career, task, completed)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, career, task)
                DO UPDATE SET completed = excluded.completed
            """, (user_id, slug, task, completed))

            db.commit()
        elif is_ajax:
            return jsonify({"ok": False, "error": "Invalid milestone."}), 400

        if is_ajax:
            progress_rows = db.execute("""
                SELECT task, completed FROM roadmap_progress
                WHERE user_id = ? AND career = ?
            """, (user_id, slug)).fetchall()
            updated_progress = {row["task"]: row["completed"] for row in progress_rows}
            total = len(roadmap_items)
            completed_count = sum(
                1 for title, _ in roadmap_items if updated_progress.get(title, 0)
            )
            pending_count = total - completed_count
            percentage = round(completed_count / total * 100) if total > 0 else 0

            latest_for_career = db.execute("""
                SELECT category_scores FROM assessments
                WHERE user_id = ? AND career = ?
                ORDER BY id DESC
                LIMIT 1
            """, (user_id, slug)).fetchone()
            latest_any = latest_for_career or db.execute("""
                SELECT category_scores FROM assessments
                WHERE user_id = ?
                ORDER BY id DESC
                LIMIT 1
            """, (user_id,)).fetchone()
            cat_scores = _safe_json_loads(latest_any["category_scores"]) if latest_any else {}
            updated_skill_progress = _compute_skill_progress(
                slug, career, updated_progress, cat_scores
            )

            return jsonify({
                "ok": True,
                "task": task,
                "completed": bool(completed),
                "completed_count": completed_count,
                "pending_count": pending_count,
                "total": total,
                "percentage": percentage,
                "skill_progress": updated_skill_progress,
            })

        return redirect(url_for("roadmap", slug=slug))

    progress_rows = db.execute("""
        SELECT task, completed FROM roadmap_progress
        WHERE user_id = ? AND career = ?
    """, (user_id, slug)).fetchall()

    progress = {row["task"]: row["completed"] for row in progress_rows}

    latest_for_career = db.execute("""
        SELECT category_scores FROM assessments
        WHERE user_id = ? AND career = ?
        ORDER BY id DESC
        LIMIT 1
    """, (user_id, slug)).fetchone()

    latest_any = latest_for_career or db.execute("""
        SELECT category_scores FROM assessments
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 1
    """, (user_id,)).fetchone()

    category_scores = _safe_json_loads(latest_any["category_scores"]) if latest_any else {}

    milestones = personalize_roadmap(slug, career, category_scores)
    skill_progress = _compute_skill_progress(slug, career, progress, category_scores)
    priority_skills = [sp for sp in skill_progress if sp["is_priority"]]

    total = len(roadmap_items)
    completed_count = sum(
        1 for title, _ in roadmap_items if progress.get(title, 0)
    )
    pending_count = total - completed_count
    percentage = round(completed_count / total * 100) if total > 0 else 0

    return render_template(
        "roadmap.html",
        career=career,
        slug=slug,
        milestones=milestones,
        has_assessment=bool(category_scores),
        progress=progress,
        percentage=percentage,
        completed_count=completed_count,
        pending_count=pending_count,
        total=total,
        skill_progress=skill_progress,
        priority_skills=priority_skills,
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

    return render_template(
        "history.html",
        records=records,
        careers=CAREERS
    )


# ---------------- MENTOR ----------------

@app.route("/mentor", methods=["GET", "POST"])
@login_required
def mentor():
    user_id = session["user_id"]
    profile_data = get_profile_data(user_id)
    db = get_db()
    latest_assessment = db.execute("""
        SELECT * FROM assessments
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 1
    """, (user_id,)).fetchone()

    if request.method == "POST":
        question = request.form.get("question", "").strip()

        if not question:
            flash("Please enter a question.", "warning")
            return redirect(url_for("mentor"))

        if len(question) > MAX_MENTOR_QUESTION_LENGTH:
            flash(
                f"Question must be {MAX_MENTOR_QUESTION_LENGTH} characters or fewer.",
                "danger"
            )
            return redirect(url_for("mentor"))

        chat_history = list(session.get("mentor_chat", []))
        response = mentor_response(question, profile_data, latest_assessment)

        chat_history.append({
            "question": question,
            "response": response
        })

        session["mentor_chat"] = chat_history[-MAX_MENTOR_HISTORY:]
        return redirect(url_for("mentor"))

    return render_template(
        "mentor.html",
        chat_history=session.get("mentor_chat", [])
    )


@app.route("/mentor/clear", methods=["POST"])
@login_required
def clear_mentor_chat():
    session.pop("mentor_chat", None)
    flash("Mentor chat history cleared.", "info")
    return redirect(url_for("mentor"))


# ---------------- AI MENTOR RESPONSE ----------------


def _build_mentor_context(profile=None, latest_assessment=None):
    skills = (profile["skills"] or "").strip() if profile else ""
    interests = (profile["interests"] or "").strip() if profile else ""
    goal = (profile["goal"] or "").strip() if profile else ""
    branch = (profile["branch"] or "").strip() if profile else ""

    assessed_name = None
    assessed_score = None
    strong_skills = []
    weak_skills = []

    if latest_assessment:
        slug = latest_assessment["career"]
        career = CAREERS.get(slug)
        assessed_name = career["name"] if career else slug.replace("-", " ").title()
        assessed_score = latest_assessment["score"]
        try:
            category_scores = json.loads(latest_assessment["category_scores"])
        except (TypeError, ValueError):
            category_scores = {}

        target_skills = career["skills"] if career else list(category_scores.keys())
        for skill in target_skills:
            val = category_scores.get(skill, 25)
            if val >= 65:
                strong_skills.append(f"{skill} ({val}%)")
            else:
                weak_skills.append(f"{skill} ({val}%)")

    return {
        "skills": skills,
        "interests": interests,
        "goal": goal,
        "branch": branch,
        "assessed_name": assessed_name,
        "assessed_score": assessed_score,
        "strong_skills": strong_skills,
        "weak_skills": weak_skills,
    }


def mentor_response(question, profile=None, latest_assessment=None):
    question = question.lower().strip()
    words = [word.strip(".,!?;:") for word in question.split()]
    ctx = _build_mentor_context(profile, latest_assessment)

    if any(word in words for word in ["hello", "hi", "hey"]):
        parts = ["Hello! Welcome to SKILLMAP AI."]
        if ctx["goal"]:
            parts.append(f"I see your current career goal is {ctx['goal']}.")
        if ctx["assessed_name"]:
            parts.append(
                f"Your latest {ctx['assessed_name']} assessment scored {ctx['assessed_score']}%."
            )
        parts.append("Tell me what you want to learn or ask about your career path.")
        return " ".join(parts)

    # Career guidance
    elif any(word in question for word in [
        "career", "career path", "which field",
        "which path", "confused about career", "recommend"
    ]):
        lines = []
        if ctx["skills"] or ctx["interests"] or ctx["branch"] or ctx["goal"]:
            profile_bits = []
            if ctx["skills"]:
                profile_bits.append(f"skills ({ctx['skills']})")
            if ctx["interests"]:
                profile_bits.append(f"interests ({ctx['interests']})")
            if ctx["branch"]:
                profile_bits.append(f"branch ({ctx['branch']})")
            if ctx["goal"]:
                profile_bits.append(f"goal ({ctx['goal']})")
            lines.append("Based on your profile " + ", ".join(profile_bits) + ":")
        else:
            lines.append(
                "You have not added your skills or interests in your profile yet, "
                "so here is a general guide across our supported paths:"
            )

        recs = recommend_careers(
            profile,
            [latest_assessment] if latest_assessment else None
        )
        top_recs = [r for r in recs if r["match_score"] > 0][:3] or recs[:3]
        for idx, rec in enumerate(top_recs, start=1):
            lines.append(
                f"{idx}. {rec['career']['name']} ({rec['match_label']}, {rec['match_score']}%): "
                f"{rec['reason']}"
            )

        if ctx["assessed_name"]:
            lines.append(
                f"Latest assessment: {ctx['assessed_name']} ({ctx['assessed_score']}%)."
            )
            if ctx["weak_skills"]:
                lines.append(
                    "Focus areas to improve: " + ", ".join(ctx["weak_skills"]) + "."
                )
        else:
            lines.append(
                "Tip: Update your Profile and take a Skill Assessment for a more tailored recommendation."
            )

        return "\n\n".join(lines)

    elif any(word in question for word in ["score", "assessment", "weak", "improve", "skill"]):
        if ctx["assessed_name"]:
            lines = [
                f"In your latest {ctx['assessed_name']} assessment, you scored {ctx['assessed_score']}%."
            ]
            if ctx["strong_skills"]:
                lines.append("Your strengths: " + ", ".join(ctx["strong_skills"]) + ".")
            if ctx["weak_skills"]:
                lines.append(
                    "Prioritise these areas next: " + ", ".join(ctx["weak_skills"])
                    + ". Check your personalised roadmap for matching milestones."
                )
            else:
                lines.append("All assessed skills are in good shape! Keep building portfolio projects.")
            return "\n\n".join(lines)

        if ctx["skills"]:
            return (
                f"Your profile lists these skills: {ctx['skills']}. "
                "Take a career assessment from the Careers page to measure your strengths "
                "and uncover specific areas to improve."
            )
        return (
            "Add your current skills in your Profile and complete a career assessment "
            "so I can highlight your strengths and areas to improve."
        )

    elif "python" in question:
        reply = (
            "Python is a versatile programming language used in "
            "Software Development, Data Science, AI/ML and backend web development. "
            "Strengthen variables, loops, functions, data structures and OOP, then build small projects."
        )
        if ctx["skills"] and "python" in ctx["skills"].lower():
            reply += " Since Python is already in your profile skills, focus on modular projects and testing."
        return reply

    elif "data science" in question:
        reply = (
            "Data Science combines programming, statistics and data analysis. "
            "Learn Python, NumPy, Pandas, data visualisation, statistics "
            "and Machine Learning. Build projects using real datasets."
        )
        if ctx["weak_skills"]:
            reply += f" From your latest assessment, keep working on: {', '.join(ctx['weak_skills'])}."
        return reply

    elif "machine learning" in question or "ml" in words:
        reply = (
            "Start with Python, linear algebra, calculus basics and statistics. "
            "Then learn regression, classification, decision trees "
            "and model evaluation using scikit-learn."
        )
        if ctx["assessed_name"] == "AI/ML Engineer" and ctx["weak_skills"]:
            reply += f" Your priority skills to develop are: {', '.join(ctx['weak_skills'])}."
        return reply

    elif "web development" in question or "website" in question:
        reply = (
            "Start with semantic HTML, responsive CSS and JavaScript. Then learn backend "
            "development using Flask and database management using SQL. "
            "Build and deploy a complete website."
        )
        if ctx["skills"]:
            reply += f" You can build on your listed skills ({ctx['skills']}) as you create web projects."
        return reply

    elif "ui" in words or "ux" in words or "design" in question:
        return (
            "Start with visual hierarchy, typography, colour contrast and user research. "
            "Practise wireframing and interactive prototyping in Figma, then test usability with real users."
        )

    elif "project" in question:
        if ctx["goal"]:
            return (
                f"To support your goal ({ctx['goal']}), pick a project that exercises your target skills "
                "such as a portfolio web app, an interactive data dashboard, or an automated utility, "
                "and document it clearly."
            )
        return (
            "Some beginner project ideas include a student management "
            "system, weather application, expense tracker and "
            "data analysis dashboard. Choose one aligned with your chosen career and build it step by step."
        )

    elif "resume" in question:
        extra = f" Be sure to highlight your skills ({ctx['skills']})." if ctx["skills"] else ""
        return (
            "Include your education, technical skills, projects, "
            "certifications and achievements. Explain your projects "
            "clearly and highlight the technologies you used." + extra
        )

    elif "interview" in question:
        return (
            "Prepare programming fundamentals, problem solving, OOP, DBMS, "
            "and clear explanations of your projects and design choices. "
            "Practise walking through your solutions aloud."
        )

    elif "roadmap" in question:
        if ctx["assessed_name"] and ctx["weak_skills"]:
            return (
                f"Your {ctx['assessed_name']} roadmap already puts milestones for your weaker skills "
                f"({', '.join(ctx['weak_skills'])}) at the top. Work through those steps first and build projects to practise."
            )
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
            "AI/ML, web development, UI/UX design, projects, roadmaps and "
            "interview preparation. Could you rephrase your question "
            "so I can guide you better?"
        )



# ---------------- ERROR HANDLERS ----------------

@app.errorhandler(404)
def page_not_found(error):
    return render_template("404.html"), 404


@app.errorhandler(500)
def internal_server_error(error):
    return render_template("500.html"), 500


# ---------------- START APPLICATION ----------------

init_db()

if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
    app.run(debug=debug_mode)
