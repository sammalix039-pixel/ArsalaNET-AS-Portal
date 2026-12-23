
import os
from functools import wraps

import psycopg
from psycopg.rows import dict_row
from flask import (
    Flask, request, redirect, url_for,
    session, flash, render_template_string
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")

DATABASE_URL = os.environ.get("DATABASE_URL")

def db():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL environment variable is missing")
    return psycopg.connect(
        DATABASE_URL,
        row_factory=dict_row,
        connect_timeout=10
    )

def setup_database():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT DEFAULT 'customer'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS content (
                id SERIAL PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                content_type TEXT NOT NULL,
                poster TEXT,
                video_url TEXT,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        admin_email = os.environ.get("ADMIN_EMAIL")
        admin_password = os.environ.get("ADMIN_PASSWORD")

        if admin_email and admin_password:
            conn.execute("""
                INSERT INTO users (name, email, password, role)
                VALUES (%s, %s, %s, 'admin')
                ON CONFLICT (email) DO NOTHING
            """, (
                "Administrator",
                admin_email.lower(),
                generate_password_hash(admin_password)
            ))

BASE = """
<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ArsalaNET A-S Portal</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#080b14;color:white;font-family:Arial}
header{background:#111827;padding:18px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:12px}
.logo{font-size:23px;font-weight:bold;color:#e9c46a}
nav a{color:white;text-decoration:none;margin:7px}
main{padding:20px;max-width:1200px;margin:auto}
.hero{padding:35px 20px;background:linear-gradient(120deg,#17233b,#30213b);border-radius:15px;margin:15px 0}
h1,h2{color:#f1cf7a}
input,select,textarea{width:100%;padding:13px;margin:8px 0;border:1px solid #39445b;border-radius:7px;background:#151d2e;color:white}
button{padding:12px 20px;background:#d5ad55;border:0;border-radius:7px;font-weight:bold;cursor:pointer}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(145px,1fr));gap:17px}
.card{background:#151d2e;border-radius:10px;overflow:hidden}
.card img{width:100%;height:210px;object-fit:cover;background:#27334a}
.card div{padding:12px}
a{color:#e9c46a}
form{max-width:550px}
.player{width:100%;aspect-ratio:16/9;border:0;border-radius:12px;background:black}
.small{color:#aab4c8;font-size:13px}
.msg{padding:10px;background:#26334a;border-radius:7px;margin:10px 0}
</style>
</head>
<body>
<header>
<div class="logo">🌐 ArsalaNET A-S</div>
<nav>
<a href="/">Home</a>
<a href="/category/Movies">Movies</a>
<a href="/category/Series">Series</a>
{% if session.get('user_id') %}
<a href="/dashboard">My Account</a>
<a href="/logout">Logout</a>
{% else %}
<a href="/login">Login</a>
<a href="/register">Register</a>
{% endif %}
{% if session.get('role') == 'admin' %}
<a href="/admin">Admin</a>
{% endif %}
</nav>
</header>
<main>
{% for message in get_flashed_messages() %}
<div class="msg">{{message}}</div>
{% endfor %}
{{body|safe}}
</main>
</body>
</html>
"""

def page(body, **data):
    return render_template_string(BASE, body=render_template_string(body, **data))

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if session.get("role") != "admin":
            return "Access denied", 403
        return fn(*args, **kwargs)
    return wrapper

@app.route("/")
def home():
    with db() as conn:
        items = conn.execute(
            "SELECT * FROM content ORDER BY created_at DESC"
        ).fetchall()
    body = """
    <section class="hero">
    <h1>Welcome to ArsalaNET A-S Portal</h1>
    <p>Your entertainment destination for Movies and Series.</p>
    <p class="small">Hollywood • Bollywood • Pakistani Entertainment</p>
    </section>
    <h2>Latest Movies & Series</h2>
    <div class="grid">
    {% for x in items %}
    <div class="card">
    <a href="/watch/{{x.id}}">
    <img src="{{x.poster or ''}}" alt="Poster">
    </a>
    <div><b>{{x.title}}</b><p class="small">{{x.category}} • {{x.content_type}}</p>
    <a href="/watch/{{x.id}}">Watch Details →</a></div>
    </div>
    {% else %}
    <p>Content will appear here when the administrator adds it.</p>
    {% endfor %}
    </div>
    """
    return page(body, items=items)

@app.route("/category/<name>")
def category(name):
    with db() as conn:
        items = conn.execute(
            "SELECT * FROM content WHERE content_type=%s ORDER BY id DESC",
            (name,)
        ).fetchall()
    body = """
    <h1>{{name}}</h1><div class="grid">
    {% for x in items %}
    <div class="card">
    <a href="/watch/{{x.id}}"><img src="{{x.poster or ''}}"></a>
    <div><b>{{x.title}}</b><p>{{x.category}}</p>
    <a href="/watch/{{x.id}}">View →</a></div></div>
    {% else %}<p>No content available yet.</p>{% endfor %}
    </div>
    """
    return page(body, name=name, items=items)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or len(password) < 8:
            flash("Name, email aur minimum 8-character password zaroori hain.")
        else:
            try:
                with db() as conn:
                    conn.execute("""
                        INSERT INTO users(name,email,password,role)
                        VALUES(%s,%s,%s,'customer')
                    """, (name, email, generate_password_hash(password)))
                flash("Account created. Ab login karein.")
                return redirect("/login")
            except psycopg.errors.UniqueViolation:
                flash("This email is already registered.")

    return page("""
    <h1>Create Account</h1>
    <form method="post">
    <input name="name" placeholder="Your name" required>
    <input name="email" type="email" placeholder="Email" required>
    <input name="password" type="password" minlength="8" placeholder="Password (8 characters minimum)" required>
    <button>Create Account</button></form>
    """)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with db() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE email=%s", (email,)
            ).fetchone()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            return redirect("/admin" if user["role"] == "admin" else "/dashboard")
        flash("Email ya password ghalat hai.")

    return page("""
    <h1>Login</h1>
    <form method="post">
    <input name="email" type="email" placeholder="Email" required>
    <input name="password" type="password" placeholder="Password" required>
    <button>Login</button></form>
    """)

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

@app.route("/dashboard")
@login_required
def dashboard():
    return page("""
    <h1>Welcome {{name}}</h1>
    <p>Your ArsalaNET A-S customer account is active.</p>
    """, name=session.get("name"))

@app.route("/watch/<int:item_id>")
def watch(item_id):
    with db() as conn:
        item = conn.execute(
            "SELECT * FROM content WHERE id=%s", (item_id,)
        ).fetchone()
    if not item:
        return "Content not found", 404

    return page("""
    <h1>{{x.title}}</h1>
    <p>{{x.category}} • {{x.content_type}}</p>
    <img src="{{x.poster or ''}}" style="width:150px;border-radius:8px">
    <p>{{x.description or ''}}</p>
    {% if x.video_url %}
    <iframe class="player" src="{{x.video_url}}"
    allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>
    {% else %}
    <p>Video player will be available when an authorized video link is added.</p>
    {% endif %}
    """, x=item)

@app.route("/admin", methods=["GET", "POST"])
@admin_required
def admin():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "")
        content_type = request.form.get("content_type", "")
        poster = request.form.get("poster", "").strip()
        video_url = request.form.get("video_url", "").strip()
        description = request.form.get("description", "").strip()

        if title and category and content_type:
            if poster and not poster.startswith("https://"):
                flash("Poster link HTTPS hona chahiye.")
            elif video_url and not video_url.startswith("https://"):
                flash("Video link HTTPS hona chahiye.")
            else:
                with db() as conn:
                    conn.execute("""
                        INSERT INTO content
                        (title,category,content_type,poster,video_url,description)
                        VALUES(%s,%s,%s,%s,%s,%s)
                    """, (title, category, content_type, poster, video_url, description))
                flash("Content added successfully.")
                return redirect("/admin")

    with db() as conn:
        items = conn.execute(
            "SELECT id,title FROM content ORDER BY id DESC"
        ).fetchall()

    return page("""
    <h1>Admin Dashboard</h1>
    <h2>Add Movie or Series</h2>
    <form method="post">
    <input name="title" placeholder="Movie / Series title" required>
    <select name="category">
    <option>Hollywood</option><option>Bollywood</option>
    <option>Pakistani</option><option>Other</option>
    </select>
    <select name="content_type">
    <option>Movies</option><option>Series</option>
    </select>
    <input name="poster" placeholder="Poster image HTTPS URL">
    <input name="video_url" placeholder="Authorized embed video HTTPS URL">
    <textarea name="description" placeholder="Description"></textarea>
    <button>Add Content</button></form>
    <h2>Existing Content</h2>
    {% for x in items %}<p>{{x.id}} - {{x.title}}</p>
    {% else %}<p>No content added yet.</p>{% endfor %}
    """, items=items)

@app.route("/health")
def health():
    return {"status": "ok", "app": "ArsalaNET A-S Portal"}

if __name__ == "__main__":
    setup_database()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
