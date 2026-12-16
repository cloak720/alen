import os
import uuid

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from database import IntegrityError, is_duplicate
from models import requests as request_model
from models import reviews as review_model
from models import skills as skill_model
from models import users as user_model
from utils import clean, login_required, normalize_skill, password_problem, valid_email

bp = Blueprint("skills", __name__)


@bp.route("/explore")
@login_required
def explore():
    filters = {
        "q": clean(request.args.get("q"), 80),
        "skill": clean(request.args.get("skill"), 60),
        "department": clean(request.args.get("department"), 100),
        "level": request.args.get("level") if request.args.get("level") in skill_model.LEVELS else "",
        "sort": request.args.get("sort") if request.args.get("sort") in ("rating", "newest", "name") else "rating",
    }
    students = skill_model.explore(
        g.user["user_id"], filters["q"] or None, filters["skill"] or None,
        filters["department"] or None, filters["level"] or None, filters["sort"],
    )
    return render_template(
        "students/explore.html",
        students=students,
        filters=filters,
        active_filters=any(filters[k] for k in ("q", "skill", "department", "level")),
        departments=user_model.departments(),
        skill_names=skill_model.all_names(),
        levels=skill_model.LEVELS,
    )


@bp.route("/matches")
@login_required
def matches():
    results, mine = skill_model.compute_matches(g.user["user_id"])
    view = request.args.get("view", "all")
    if view == "mutual":
        shown = [m for m in results if m["mutual"]]
    elif view == "teachers":
        shown = [m for m in results if m["teaches_me"]]
    elif view == "learners":
        shown = [m for m in results if m["learns_mine"]]
    else:
        view, shown = "all", results
    return render_template(
        "students/matches.html",
        matches=shown,
        total=len(results),
        counts={
            "mutual": sum(1 for m in results if m["mutual"]),
            "teachers": sum(1 for m in results if m["teaches_me"]),
            "learners": sum(1 for m in results if m["learns_mine"]),
        },
        view=view,
        mine=mine,
    )


@bp.route("/students/<int:user_id>")
@login_required
def profile(user_id):
    student = user_model.get_by_id(user_id)
    if student is None:
        abort(404)
    is_me = user_id == g.user["user_id"]
    skills = skill_model.for_user(user_id)

    match = None
    active = []
    if not is_me:
        results, _ = skill_model.compute_matches(g.user["user_id"])
        match = next((m for m in results if m["user_id"] == user_id), None)
        active = request_model.active_with(g.user["user_id"], user_id)

    requested_labels = {a["skill_label"] for a in active if a["sender_id"] == g.user["user_id"]}
    return render_template(
        "students/profile.html",
        student=student,
        skills=skills,
        is_me=is_me,
        match=match,
        active=active,
        requested_labels=requested_labels,
        reviews=review_model.received(user_id, limit=20),
        distribution=review_model.distribution(user_id),
    )


# ------------------------------------------------------------------ edit profile

def _allowed_image(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in current_app.config["ALLOWED_IMAGE_EXTENSIONS"]


@bp.route("/profile/edit", methods=["GET", "POST"])
@login_required
def edit_profile():
    uid = g.user["user_id"]
    tab = request.args.get("tab", "profile")
    errors = {}
    form = dict(g.user)

    if request.method == "POST":
        action = "remove_photo" if request.form.get("remove_photo") else request.form.get("action")

        if action == "profile":
            form = {
                "full_name": clean(request.form.get("full_name"), 100),
                "email": clean(request.form.get("email"), 150).lower(),
                "college": clean(request.form.get("college"), 150),
                "department": clean(request.form.get("department"), 100),
                "bio": (request.form.get("bio") or "").strip()[:500],
                "profile_image": g.user["profile_image"],
                "user_id": uid,
            }
            if len(form["full_name"]) < 2:
                errors["full_name"] = "Enter your full name."
            if not valid_email(form["email"]):
                errors["email"] = "Enter a valid email address."
            elif user_model.email_exists(form["email"], exclude_id=uid):
                errors["email"] = "Another account already uses this email."
            if len(form["college"]) < 2:
                errors["college"] = "Enter your college."
            if len(form["department"]) < 2:
                errors["department"] = "Enter your department."

            file = request.files.get("profile_image")
            new_image = None
            if file and file.filename:
                if not _allowed_image(file.filename):
                    errors["profile_image"] = "Use a PNG, JPG or WEBP image."
                else:
                    ext = secure_filename(file.filename).rsplit(".", 1)[1].lower()
                    new_image = f"u{uid}_{uuid.uuid4().hex[:10]}.{ext}"

            if not errors:
                try:
                    user_model.update_profile(uid, form["full_name"], form["email"], form["college"],
                                              form["department"], form["bio"] or None)
                except IntegrityError as err:
                    if not is_duplicate(err):
                        raise
                    errors["email"] = "Another account already uses this email."
                else:
                    if new_image:
                        file.save(os.path.join(current_app.config["UPLOAD_FOLDER"], new_image))
                        old = g.user["profile_image"]
                        user_model.update_image(uid, new_image)
                        if old:
                            try:
                                os.remove(os.path.join(current_app.config["UPLOAD_FOLDER"], old))
                            except OSError:
                                pass
                    flash("Profile updated.", "success")
                    return redirect(url_for("skills.edit_profile"))
            tab = "profile"

        elif action == "remove_photo":
            old = g.user["profile_image"]
            if old:
                user_model.update_image(uid, None)
                try:
                    os.remove(os.path.join(current_app.config["UPLOAD_FOLDER"], old))
                except OSError:
                    pass
                flash("Profile photo removed.", "success")
            return redirect(url_for("skills.edit_profile"))

        elif action == "add_skill":
            name = normalize_skill(request.form.get("skill_name"))
            skill_type = request.form.get("skill_type")
            level = request.form.get("proficiency_level")
            if len(name) < 2:
                flash("Enter a skill name (at least 2 characters).", "error")
            elif skill_type not in skill_model.TYPES:
                flash("Choose whether you teach or want to learn this skill.", "error")
            elif level not in skill_model.LEVELS:
                flash("Choose a proficiency level.", "error")
            else:
                # match an existing spelling so matching works across students
                existing = {n.lower(): n for n in skill_model.all_names()}
                name = existing.get(name.lower(), name)
                try:
                    skill_model.add(uid, name, skill_type, level)
                    verb = "teach" if skill_type == "TEACH" else "learn"
                    flash(f"Added “{name}” to skills you {verb}.", "success")
                except IntegrityError as err:
                    if not is_duplicate(err):
                        raise
                    flash(f"“{name}” is already on that list.", "error")
            return redirect(url_for("skills.edit_profile", tab="skills"))

        elif action == "update_skill":
            level = request.form.get("proficiency_level")
            if level in skill_model.LEVELS and skill_model.update_level(
                    request.form.get("skill_id", type=int), uid, level):
                flash("Skill level updated.", "success")
            else:
                flash("Couldn't update that skill.", "error")
            return redirect(url_for("skills.edit_profile", tab="skills"))

        elif action == "delete_skill":
            if skill_model.delete(request.form.get("skill_id", type=int), uid):
                flash("Skill removed.", "success")
            else:
                flash("Couldn't remove that skill.", "error")
            return redirect(url_for("skills.edit_profile", tab="skills"))

        elif action == "password":
            current = request.form.get("current_password", "")
            new = request.form.get("new_password", "")
            confirm = request.form.get("confirm_password", "")
            if not check_password_hash(user_model.get_password_hash(uid), current):
                errors["current_password"] = "Current password is incorrect."
            elif password_problem(new):
                errors["new_password"] = password_problem(new)
            elif new != confirm:
                errors["confirm_password"] = "Passwords don't match."
            else:
                user_model.update_password(uid, generate_password_hash(new))
                flash("Password changed.", "success")
                return redirect(url_for("skills.edit_profile", tab="security"))
            tab = "security"
        else:
            abort(400)

    return render_template(
        "students/edit_profile.html",
        form=form,
        errors=errors,
        tab=tab if tab in ("profile", "skills", "security") else "profile",
        skills=skill_model.for_user(uid),
        levels=skill_model.LEVELS,
        skill_names=skill_model.all_names(),
        departments=user_model.departments(),
    )
