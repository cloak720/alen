"""Shared helpers: login protection, CSRF tokens, input validation,
and Jinja filters."""
import re
import secrets
from datetime import datetime
from functools import wraps
from urllib.parse import urlparse

from flask import abort, flash, g, redirect, request, session, url_for

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


# ---------------------------------------------------------------- auth

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "info")
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)
    return wrapped


def guest_only(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is not None:
            return redirect(url_for("dashboard.home"))
        return view(*args, **kwargs)
    return wrapped


def safe_next(target):
    """Only allow redirects back into this site after login."""
    if not target:
        return None
    parts = urlparse(target)
    if parts.scheme or parts.netloc or not target.startswith("/"):
        return None
    return target


# ---------------------------------------------------------------- csrf

def csrf_token():
    token = session.get("_csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf"] = token
    return token


def check_csrf():
    if request.method != "POST":
        return
    sent = request.form.get("_csrf") or request.headers.get("X-CSRF-Token")
    if not sent or not secrets.compare_digest(sent, session.get("_csrf", "")):
        abort(400, description="Your form expired. Please go back, refresh the page and try again.")


# ---------------------------------------------------------------- validation

def clean(value, max_len=None):
    value = (value or "").strip()
    value = re.sub(r"\s+", " ", value) if "\n" not in value else value
    if max_len:
        value = value[:max_len]
    return value


def valid_email(value):
    return bool(EMAIL_RE.match(value or "")) and len(value) <= 150


def password_problem(pw):
    if len(pw) < 8:
        return "Password must be at least 8 characters."
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "Password needs at least one letter and one number."
    return None


def parse_datetime_local(value):
    """Parse an <input type=datetime-local> value."""
    value = (value or "").strip()
    if not value:
        return None
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ValueError("Invalid date and time.")


def normalize_skill(name):
    name = clean(name, 60)
    if not name:
        return ""
    # keep acronyms (SQL, UI/UX) as typed, title-case plain lowercase words
    return " ".join(w if any(c.isupper() for c in w) else w.capitalize() for w in name.split(" "))


# ---------------------------------------------------------------- jinja

def _as_dt(value):
    return value if isinstance(value, datetime) else None


def fmt_dt(value, style="full"):
    value = _as_dt(value)
    if not value:
        return ""
    if style == "date":
        return value.strftime("%d %b %Y")
    if style == "short":
        return value.strftime("%d %b, %I:%M %p").replace(" 0", " ")
    if style == "time":
        return value.strftime("%I:%M %p").lstrip("0")
    if style == "input":
        return value.strftime("%Y-%m-%dT%H:%M")
    return value.strftime("%a, %d %b · %I:%M %p").replace("· 0", "· ")


def time_ago(value):
    value = _as_dt(value)
    if not value:
        return ""
    secs = (datetime.now() - value).total_seconds()
    future = secs < 0
    secs = abs(secs)
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if secs >= size:
            n = int(secs // size)
            if unit == "d" and n > 30:
                return value.strftime("%d %b %Y")
            return f"in {n}{unit}" if future else f"{n}{unit} ago"
    return "just now"


def initials(name):
    parts = [p for p in (name or "?").split() if p]
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


AVATAR_TONES = ["#F0531C", "#0D99FF", "#1F8A70", "#8F2E3F", "#C2410C", "#2E7FC2", "#14202B", "#7A5AF8"]


def avatar_tone(seed):
    return AVATAR_TONES[sum(map(ord, str(seed))) % len(AVATAR_TONES)]


def register_filters(app):
    app.jinja_env.filters["dt"] = fmt_dt
    app.jinja_env.filters["ago"] = time_ago
    app.jinja_env.filters["initials"] = initials
    app.jinja_env.filters["tone"] = avatar_tone
    app.jinja_env.globals["csrf_token"] = csrf_token
