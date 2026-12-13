import logging
import sqlite3

from flask import Flask, g, jsonify
from werkzeug.exceptions import HTTPException

log = logging.getLogger(__name__)


class ApiError(Exception):
    """An error the caller can act on. Becomes {"error": {...}, "request_id": ...}."""

    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


def _body(code: str, message: str, details: dict | None = None) -> dict:
    error = {"code": code, "message": message}
    if details:
        error["details"] = details
    return {"error": error, "request_id": g.get("request_id")}


def register(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def api_error(e: ApiError):
        return jsonify(_body(e.code, e.message, e.details)), e.status

    @app.errorhandler(HTTPException)
    def http_error(e: HTTPException):
        return jsonify(_body(e.name.lower().replace(" ", "_"), e.description)), e.code

    @app.errorhandler(sqlite3.OperationalError)
    def database_busy(e: sqlite3.OperationalError):
        if "locked" in str(e):  # another write held the lock longer than the 5 s timeout
            log.warning("database busy: %s", e)
            return jsonify(_body("busy", "Please try again in a moment.")), 503
        return unexpected(e)

    @app.errorhandler(Exception)
    def unexpected(e: Exception):
        log.exception("unhandled error")  # the traceback goes to logs; the caller gets the request id to quote
        return jsonify(_body("internal_error", "Something went wrong. Nothing was saved.")), 500
