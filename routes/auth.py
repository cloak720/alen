from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import IntegrityError, is_duplicate
from models import users as user_model
from utils import clean, guest_only, password_problem, safe_next, valid_email

bp = Blueprint("auth", __name__)


@bp.route("/register", methods=["GET", "POST"])
@guest_only
def register():
    form = {}
    errors = {}
    if request.method == "POST":
        form = {
            "full_name": clean(request.form.get("full_name"), 100),
            "email": clean(request.form.get("email"), 150).lower(),
            "college": clean(request.form.get("college"), 150),
            "department": clean(request.form.get("department"), 100),
        }
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if len(form["full_name"]) < 2:
            errors["full_name"] = "Enter your full name."
        if not valid_email(form["email"]):
            errors["email"] = "Enter a valid email address."
        elif user_model.email_exists(form["email"]):
            errors["email"] = "An account with this email already exists."
        if len(form["college"]) < 2:
            errors["college"] = "Enter your college."
        if len(form["department"]) < 2:
            errors["department"] = "Enter your department or course."
        problem = password_problem(password)
        if problem:
            errors["password"] = problem
        elif password != confirm:
            errors["confirm_password"] = "Passwords don't match."

        if not errors:
            try:
                user_id = user_model.create(
                    form["full_name"], form["email"], generate_password_hash(password),
                    form["college"], form["department"],
                )
            except IntegrityError as err:
                if not is_duplicate(err):
                    raise
                errors["email"] = "An account with this email already exists."
            else:
                session.clear()
                session["user_id"] = user_id
                session.permanent = True
                flash("Welcome to SkillSwap! Add the skills you teach and want to learn.", "success")
                return redirect(url_for("skills.edit_profile", tab="skills"))

    return render_template("auth/register.html", form=form, errors=errors,
                           departments=user_model.departments())


@bp.route("/login", methods=["GET", "POST"])
@guest_only
def login():
    email = ""
    error = None
    if request.method == "POST":
        email = clean(request.form.get("email"), 150).lower()
        password = request.form.get("password", "")
        user = user_model.get_by_email(email) if email else None
        if user is None or not check_password_hash(user["password"], password):
            error = "That email and password combination didn't work."
        else:
            session.clear()
            session["user_id"] = user["user_id"]
            session.permanent = bool(request.form.get("remember"))
            flash(f"Welcome back, {user['full_name'].split()[0]}.", "success")
            return redirect(safe_next(request.args.get("next")) or url_for("dashboard.home"))
    return render_template("auth/login.html", email=email, error=error)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("dashboard.index"))
