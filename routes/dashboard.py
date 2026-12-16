from datetime import datetime

from flask import Blueprint, g, render_template

from models import chat as chat_model
from models import requests as request_model
from models import reviews as review_model
from models import sessions as session_model
from models import skills as skill_model
from models import users as user_model
from utils import login_required

bp = Blueprint("dashboard", __name__)


@bp.route("/")
def index():
    return render_template(
        "index.html",
        stats=user_model.platform_stats(),
        popular=skill_model.popular(10),
    )


@bp.route("/dashboard")
@login_required
def home():
    uid = g.user["user_id"]
    now = datetime.now()
    matches, mine = skill_model.compute_matches(uid)
    all_sessions = session_model.for_user(uid)
    upcoming = [s for s in all_sessions if s["status"] == "SCHEDULED" and s["scheduled_at"] >= now]
    awaiting = [s for s in all_sessions if s["status"] == "SCHEDULED" and s["scheduled_at"] < now]
    incoming = [r for r in request_model.incoming(uid, "PENDING")]

    profile_steps = [
        ("Add a profile photo", bool(g.user["profile_image"])),
        ("Write a short bio", bool(g.user["bio"])),
        ("List a skill you can teach", bool(mine["teach"])),
        ("List a skill you want to learn", bool(mine["learn"])),
    ]

    return render_template(
        "dashboard/home.html",
        stats=session_model.stats(uid),
        req_counts=request_model.counts(uid),
        unread=chat_model.unread_total(uid),
        matches=matches[:4],
        match_total=len(matches),
        mutual_total=sum(1 for m in matches if m["mutual"]),
        upcoming=upcoming[:4],
        awaiting=awaiting,
        incoming=incoming[:4],
        conversations=chat_model.conversations(uid)[:4],
        pending_reviews=review_model.pending(uid),
        mine=mine,
        profile_steps=profile_steps,
        profile_done=sum(1 for _, done in profile_steps if done),
    )
