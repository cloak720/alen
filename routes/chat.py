from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for

from models import chat as chat_model
from models import requests as request_model
from models import sessions as session_model
from utils import fmt_dt, login_required

bp = Blueprint("chat", __name__, url_prefix="/chat")


def _open_thread(request_id):
    """Return the request if the current user may chat in it, else 404/403."""
    req = request_model.get(request_id)
    if not request_model.is_participant(req, g.user["user_id"]):
        abort(404)
    if req["status"] != "ACCEPTED":
        abort(403, description="Chat opens only after a learning request is accepted.")
    return req


def _serialize(m):
    return {
        "id": m["message_id"],
        "mine": m["sender_id"] == g.user["user_id"],
        "text": m["message_text"],
        "time": fmt_dt(m["sent_at"], "time"),
        "date": fmt_dt(m["sent_at"], "date"),
        "read": bool(m["is_read"]),
    }


@bp.route("/")
@login_required
def index():
    convos = chat_model.conversations(g.user["user_id"])
    if convos and request.args.get("list") is None:
        # on wide screens go straight into the latest conversation
        return redirect(url_for("chat.thread", request_id=convos[0]["request_id"]))
    return render_template("chat/index.html", conversations=convos, current=None)


@bp.route("/<int:request_id>")
@login_required
def thread(request_id):
    req = _open_thread(request_id)
    uid = g.user["user_id"]
    chat_model.mark_read(request_id, uid)
    partner_is_sender = req["receiver_id"] == uid
    partner = {
        "user_id": req["sender_id"] if partner_is_sender else req["receiver_id"],
        "full_name": req["sender_name"] if partner_is_sender else req["receiver_name"],
        "department": req["sender_department"] if partner_is_sender else req["receiver_department"],
        "profile_image": req["sender_image"] if partner_is_sender else req["receiver_image"],
    }
    upcoming = [s for s in session_model.for_request(request_id, uid) if s["status"] == "SCHEDULED"]
    return render_template(
        "chat/index.html",
        conversations=chat_model.conversations(uid),
        current=req,
        partner=partner,
        my_role="teaching" if partner_is_sender else "learning",
        messages=chat_model.messages(request_id),
        upcoming=upcoming[:1],
    )


@bp.route("/<int:request_id>/send", methods=["POST"])
@login_required
def send(request_id):
    _open_thread(request_id)
    text = (request.form.get("message") or "").strip()
    wants_json = request.headers.get("X-Requested-With") == "fetch"

    if not text or len(text) > 2000:
        error = "Messages must be between 1 and 2000 characters."
        if wants_json:
            return jsonify(ok=False, error=error), 400
        flash(error, "error")
        return redirect(url_for("chat.thread", request_id=request_id))

    chat_model.send(request_id, g.user["user_id"], text)
    if wants_json:
        after = request.form.get("after", type=int) or 0
        return jsonify(ok=True, messages=[_serialize(m) for m in chat_model.messages(request_id, after)])
    return redirect(url_for("chat.thread", request_id=request_id))


@bp.route("/<int:request_id>/poll")
@login_required
def poll(request_id):
    _open_thread(request_id)
    after = request.args.get("after", type=int) or 0
    msgs = chat_model.messages(request_id, after)
    if msgs:
        chat_model.mark_read(request_id, g.user["user_id"])
    return jsonify(ok=True, messages=[_serialize(m) for m in msgs],
                   unread=chat_model.unread_total(g.user["user_id"]))
