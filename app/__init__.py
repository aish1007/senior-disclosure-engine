import os

from dotenv import load_dotenv
from flask import Flask, Response, jsonify

from app.db import list_tables
from app.interviews import load_sample_interview


def create_app() -> Flask:
    load_dotenv()
    app = Flask(__name__)
    app.config["APP_ENV"] = os.getenv("APP_ENV", "development")
    app.config["DATABASE_URL"] = os.getenv("DATABASE_URL", "sqlite:///./acme.db")

    @app.get("/health")
    def health():
        return jsonify(status="ok", env=app.config["APP_ENV"])

    @app.get("/database/tables")
    def database_tables():
        # Minimal read example using the configured acme.db connection.
        return jsonify(tables=list_tables())

    @app.get("/sample-interview")
    def sample_interview():
        # Convenience endpoint for the starter only. Replace with your own API.
        return Response(load_sample_interview(), mimetype="text/markdown")

    return app
