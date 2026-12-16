from datetime import datetime, timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from models import requests as request_model
from models import sessions as session_model
from utils import clean, login_required, parse_datetime_local

bp = Blueprint("sessions", __name__, url_prefix="/sessions")

DURATIONS = [30, 45, 60, 90, 120]
MODES = ["Online", "In person"]


@bp.route("/")
@login_required
def index():
    uid = g.user["user_id"]
    now = datetime.now()
    rows = session_model.for_user(uid)
    tab = request.args.get("tab", "upcoming")
    groups = {
        "upcoming": [s for s in rows if s["status"] == "SCHEDULED" and s["scheduled_at"] >= now],
        "awaiting": [s for s in rows if s["status"] == "SCHEDULED" and s["scheduled_at"] < now],
        "completed": sorted([s for s in rows if s["status"] == "COMPLETED"],
                            key=lambda s: s["scheduled_at"], reverse=True),
        "cancelled": sorted([s for s in rows if s["status"] == "CANCELLED"],
                            key=lambda s: s["scheduled_at"], reverse=True),
    }
    if tab not in groups:
        tab = "upcoming"
    return render_template(
        "sessions/index.html",
        groups=groups,
        tab=tab,
        stats=session_model.stats(uid),
        exchanges=request_model.accepted_for(uid),
        durations=DURATIONS,
        modes=MODES,
        preselect=request.args.get("request_id", type=int),
        min_dt=(now + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M"),
    )


@bp.route("/new", methods=["POST"])
@login_required
def create():
    uid = g.user["user_id"]
    request_id = request.form.get("request_id", type=int)
    back = url_for("sessions.index", request_id=request_id)

    req = request_model.get(request_id or 0)
    if not request_model.is_participant(req, uid):
        flash("Choose one of your exchanges.", "error")
        return redirect(back)
    if req["status"] != "ACCEPTED":
        flash("Sessions can only be scheduled for accepted requests.", "error")
        return redirect(back)

    topic = clean(request.form.get("topic"), 150)
    mode = request.form.get("mode")
    location = clean(request.form.get("location"), 200)
    duration = request.form.get("duration", type=int)
    try:
        when = parse_datetime_local(request.form.get("scheduled_at"))
    except ValueError:
        when = None

    error = None
    if len(topic) < 3:
        error = "Give the session a topic (at least 3 characters)."
    elif when is None:
        error = "Choose a date and time."
    elif when <= datetime.now():
        error = "Sessions must be scheduled in the future."
    elif when > datetime.now() + timedelta(days=180):
        error = "Schedule sessions within the next six months."
    elif duration not in DURATIONS:
        error = "Choose a valid duration."
    elif mode not in MODES:
        error = "Choose online or in person."
    elif session_model.clash(request_id, when, duration):
        error = "Another session of this exchange already overlaps that time."
    if error:
        flash(error, "error")
        return redirect(back)

    session_model.create(request_id, uid, topic, when, duration, mode, location or None)
    flash("Session scheduled.", "success")
    return redirect(url_for("sessions.index"))


@bp.route("/<int:session_id>/complete", methods=["POST"])
@login_required
def complete(session_id):
    uid = g.user["user_id"]
    sess = session_model.get(session_id, uid)
    if sess is None or uid not in (sess["sender_id"], sess["receiver_id"]):
        abort(404)
    if sess["status"] != "SCHEDULED":
        flash("Only scheduled sessions can be marked as completed.", "error")
    elif sess["scheduled_at"] > datetime.now():
        flash("You can mark a session as completed once it has started.", "error")
    elif session_model.complete(session_id, uid):
        flash("Session marked as completed. Leave a review while it's fresh!", "success")
        return redirect(url_for("reviews.new", session_id=session_id))
    else:
        flash("This session could not be updated.", "error")
    return redirect(request.form.get("back") or url_for("sessions.index"))


@bp.route("/<int:session_id>/cancel", methods=["POST"])
@login_required
def cancel(session_id):
    uid = g.user["user_id"]
    sess = session_model.get(session_id, uid)
    if sess is None or uid not in (sess["sender_id"], sess["receiver_id"]):
        abort(404)
    if session_model.cancel(session_id, uid):
        flash("Session cancelled.", "info")
    else:
        flash("Only scheduled sessions can be cancelled.", "error")
    return redirect(request.form.get("back") or url_for("sessions.index"))
