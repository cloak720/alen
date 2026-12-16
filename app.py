import os
from datetime import datetime

from flask import Flask, g, render_template, request, session
from werkzeug.exceptions import HTTPException

import database
from config import Config
from models import chat as chat_model
from models import requests as request_model
from models import users as user_model
from utils import check_csrf, register_filters


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    database.init_app(app)
    register_filters(app)

    from routes.auth import bp as auth_bp
    from routes.chat import bp as chat_bp
    from routes.dashboard import bp as dashboard_bp
    from routes.requests import bp as requests_bp
    from routes.reviews import bp as reviews_bp
    from routes.sessions import bp as sessions_bp
    from routes.skills import bp as skills_bp

    for bp in (auth_bp, dashboard_bp, skills_bp, requests_bp, chat_bp, sessions_bp, reviews_bp):
        app.register_blueprint(bp)

    @app.before_request
    def load_user():
        if request.endpoint == "static":
            return
        check_csrf()
        g.user = None
        user_id = session.get("user_id")
        if user_id:
            g.user = user_model.get_by_id(user_id)
            if g.user is None:
                session.clear()

    @app.context_processor
    def inject_nav():
        data = {"now": datetime.now()}
        if getattr(g, "user", None):
            data["nav_counts"] = {
                "requests": request_model.counts(g.user["user_id"])["incoming_pending"],
                "messages": chat_model.unread_total(g.user["user_id"]),
            }
        return data

    @app.errorhandler(database.DBError)
    def handle_db_error(err):
        app.logger.exception("Database error: %s", err)
        message = database.trigger_message(err) or (
            "We couldn't reach the database. Check that MySQL is running and the "
            "credentials in .env are correct."
        )
        g.setdefault("user", None)
        return render_template("error.html", code=500, title="Database problem",
                               message=message), 500

    @app.errorhandler(HTTPException)
    def handle_http(err):
        titles = {
            400: "Bad request",
            403: "Not allowed",
            404: "Page not found",
            405: "Method not allowed",
            413: "File too large",
        }
        g.setdefault("user", None)
        message = err.description
        if err.code == 404:
            message = "The page you were looking for doesn't exist or was moved."
        if err.code == 413:
            message = "Profile pictures must be 2 MB or smaller."
        return render_template("error.html", code=err.code,
                               title=titles.get(err.code, "Something went wrong"),
                               message=message), err.code

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "0") == "1")
