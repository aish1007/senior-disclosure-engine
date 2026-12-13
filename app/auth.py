"""Who is calling, and may they use this route.

shortcut: trusts an X-User-Id header and seeds demo users; replace with SSO / signed tokens
(identity provider) before any real applicant or staff member uses this.
"""
from functools import wraps

from flask import g, request

from app.db import get_db
from app.errors import ApiError

DEMO_USERS = [
    (1, "Sudd Example", "applicant@example.com", "applicant"),
    (2, "Demo Underwriter", "underwriter@example.com", "underwriter"),
    (3, "Demo Support", "support@example.com", "support"),
    (4, "Demo Ops", "ops@example.com", "ops"),
    (5, "Template CI", "ci@example.com", "business"),
]


def seed_demo_users(conn) -> None:
    conn.executemany("INSERT OR IGNORE INTO users (id, name, email, role) VALUES (?, ?, ?, ?)", DEMO_USERS)


def require_role(*roles: str):
    def decorate(view):
        @wraps(view)
        def guarded(*args, **kwargs):
            raw = request.headers.get("X-User-Id", "")
            user = get_db().execute("SELECT id, role FROM users WHERE id = ?", (int(raw),)).fetchone() if raw.isdigit() and len(raw) < 19 else None
            if user is None:
                raise ApiError(401, "unauthenticated", "Send X-User-Id for a known user.")
            if user["role"] not in roles:
                raise ApiError(403, "forbidden", "Your role can't use this route.")
            g.user = user
            return view(*args, **kwargs)
        return guarded
    return decorate
