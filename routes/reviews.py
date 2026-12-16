from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from database import IntegrityError, is_duplicate
from models import reviews as review_model
from models import sessions as session_model
from utils import login_required

bp = Blueprint("reviews", __name__, url_prefix="/reviews")


@bp.route("/")
@login_required
def index():
    uid = g.user["user_id"]
    tab = request.args.get("tab", "received")
    if tab not in ("received", "given", "pending"):
        tab = "received"
    return render_template(
        "sessions/reviews.html",
        tab=tab,
        received=review_model.received(uid),
        given=review_model.given(uid),
        pending=review_model.pending(uid),
        distribution=review_model.distribution(uid),
    )


@bp.route("/new/<int:session_id>", methods=["GET", "POST"])
@login_required
def new(session_id):
    uid = g.user["user_id"]
    sess = session_model.get(session_id, uid)
    # only the two people in the exchange can open this page
    if sess is None or uid not in (sess["sender_id"], sess["receiver_id"]):
        abort(404)
    if sess["status"] != "COMPLETED":
        flash("You can review a session once it has been marked as completed.", "error")
        return redirect(url_for("sessions.index"))
    if sess["my_review"]:
        flash("You've already reviewed this session.", "info")
        return redirect(url_for("reviews.index", tab="given"))

    errors = {}
    rating = None
    feedback = ""
    if request.method == "POST":
        rating = request.form.get("rating", type=int)
        feedback = (request.form.get("feedback") or "").strip()
        if rating not in (1, 2, 3, 4, 5):
            errors["rating"] = "Choose a rating from 1 to 5 stars."
        if len(feedback) > 800:
            errors["feedback"] = "Keep feedback under 800 characters."
        if not errors:
            try:
                review_model.create(session_id, uid, sess["partner_id"], rating, feedback or None)
            except IntegrityError as err:
                if not is_duplicate(err):
                    raise
                flash("You've already reviewed this session.", "info")
                return redirect(url_for("reviews.index", tab="given"))
            flash(f"Thanks! Your review for {sess['partner_name']} was posted.", "success")
            return redirect(url_for("reviews.index", tab="given"))

    return render_template("sessions/review_form.html", sess=sess, errors=errors,
                           rating=rating, feedback=feedback)
