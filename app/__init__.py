import logging
import os
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from flask import Flask, g, jsonify, request

from app import api, errors
from app.auth import seed_demo_users
from app.db import close_db, get_db, init_db, list_tables
from app.templates import publish_from_file

ACME_TIME = ZoneInfo("America/Vancouver")  # "today" for ages and the 5-year rule is Acme's local date (assumption)


def create_app(overrides: dict | None = None) -> Flask:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    app = Flask(__name__)
    app.config["APP_ENV"] = os.getenv("APP_ENV", "development")
    app.config["DATABASE_URL"] = os.getenv("DATABASE_URL", "sqlite:///./acme.db")
    app.config["SOURCE_COMMIT"] = os.getenv("SOURCE_COMMIT", "local")
    app.config["CLOCK"] = lambda: datetime.now(ACME_TIME)
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024  # answers are small; refuse anything bigger before parsing it
    app.config.update(overrides or {})

    errors.register(app)
    app.teardown_appcontext(close_db)
    app.register_blueprint(api.bp)

    @app.before_request
    def request_id():
        given = request.headers.get("X-Request-Id", "")
        g.request_id = given if 0 < len(given) <= 100 and given.isprintable() else str(uuid.uuid4())

    @app.after_request
    def echo_request_id(response):
        response.headers["X-Request-Id"] = g.get("request_id", "")
        return response

    @app.get("/health")
    def health():
        return jsonify(status="ok", env=app.config["APP_ENV"])

    @app.get("/database/tables")
    def database_tables():
        # Minimal read example using the configured acme.db connection.
        return jsonify(tables=list_tables())

    with app.app_context():
        init_db()
        conn = get_db()
        seed_demo_users(conn)
        publish_from_file(conn, app.config["SOURCE_COMMIT"])  # fails start-up if the template is unsafe

    return app
