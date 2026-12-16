from datetime import datetime, timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from database import IntegrityError, is_duplicate, transaction
from models import requests as request_model
from models import sessions as session_model
from models import skills as skill_model
from models import users as user_model
from utils import login_required, parse_datetime_local

bp = Blueprint("requests", __name__, url_prefix="/requests")

STATUSES = ("PENDING", "ACCEPTED", "REJECTED", "CANCELLED")


@bp.route("/")
@login_required
def index():
    uid = g.user["user_id"]
    box = request.args.get("box", "incoming")
    if box not in ("incoming", "outgoing"):
        box = "incoming"
    status = request.args.get("status", "").upper()
    if status not in STATUSES:
        status = ""

    rows = (request_model.incoming if box == "incoming" else request_model.outgoing)(uid, status or None)
    all_rows = (request_model.incoming if box == "incoming" else request_model.outgoing)(uid)
    tally = {s: sum(1 for r in all_rows if r["status"] == s) for s in STATUSES}
    return render_template(
        "requests/index.html",
        rows=rows,
        box=box,
        status=status,
        tally=tally,
        total=len(all_rows),
        counts=request_model.counts(uid),
        now=datetime.now(),
    )


@bp.route("/new/<int:user_id>", methods=["POST"])
@login_required
def create(user_id):
    uid = g.user["user_id"]
    back = url_for("skills.profile", user_id=user_id)

    if user_id == uid:
        flash("You can't send a learning request to yourself.", "error")
        return redirect(back)
    receiver = user_model.get_by_id(user_id)
    if receiver is None:
        abort(404)

    skill = skill_model.get(request.form.get("skill_id", type=int) or 0)
    if not skill or skill["user_id"] != user_id or skill["skill_type"] != "TEACH":
        flash("Pick one of the skills this student teaches.", "error")
        return redirect(back)

    message = (request.form.get("message") or "").strip()
    if len(message) < 10:
        flash("Add a short message (at least 10 characters) so they know what you need.", "error")
        return redirect(back)
    message = message[:600]

    try:
        proposed_at = parse_datetime_local(request.form.get("proposed_at"))
    except ValueError:
        flash("That date and time isn't valid.", "error")
        return redirect(back)
    if proposed_at and proposed_at <= datetime.now():
        flash("The proposed session time must be in the future.", "error")
        return redirect(back)
    if proposed_at and proposed_at > datetime.now() + timedelta(days=180):
        flash("Propose a time within the next six months.", "error")
        return redirect(back)

    if request_model.active_between(uid, user_id, skill["skill_name"]):
        flash(f"You already have an active request with {receiver['full_name']} for {skill['skill_name']}.", "error")
        return redirect(back)

    try:
        request_model.create(uid, user_id, skill, message, proposed_at)
    except IntegrityError as err:
        if not is_duplicate(err):
            raise
        flash(f"You already have an active request with {receiver['full_name']} for {skill['skill_name']}.", "error")
        return redirect(back)

    flash(f"Request sent to {receiver['full_name']}. You'll be able to chat once they accept.", "success")
    return redirect(url_for("requests.index", box="outgoing"))


def _respond(request_id, new_status):
    uid = g.user["user_id"]
    req = request_model.get(request_id)
    if not request_model.is_participant(req, uid):
        abort(404)

    schedule = new_status == "ACCEPTED" and request.form.get("schedule_proposed") == "1"
    with transaction() as cur:
        changed = request_model.transition(cur, request_id, uid, new_status)
        if changed and schedule and req["proposed_at"] and req["proposed_at"] > datetime.now():
            session_model.create_in(cur, request_id, uid, f"First session: {req['skill_label']}",
                                    req["proposed_at"])
        else:
            schedule = False

    if not changed:
        flash("This request can no longer be changed. It may already have been answered.", "error")
    elif new_status == "ACCEPTED":
        extra = " The proposed session was added to your schedule." if schedule else ""
        flash(f"Request accepted. You can now chat with {req['sender_name']}.{extra}", "success")
        return redirect(url_for("chat.thread", request_id=request_id))
    elif new_status == "REJECTED":
        flash("Request declined.", "info")
    else:
        flash("Request cancelled.", "info")
    return redirect(request.form.get("back") or url_for("requests.index"))


@bp.route("/<int:request_id>/accept", methods=["POST"])
@login_required
def accept(request_id):
    return _respond(request_id, "ACCEPTED")


@bp.route("/<int:request_id>/reject", methods=["POST"])
@login_required
def reject(request_id):
    return _respond(request_id, "REJECTED")


@bp.route("/<int:request_id>/cancel", methods=["POST"])
@login_required
def cancel(request_id):
    return _respond(request_id, "CANCELLED")
