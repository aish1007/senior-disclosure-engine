"""Template versions: publish the repo's template file, and read a pinned version back."""
import hashlib
import json
import logging
from pathlib import Path

from app.db import transaction
from app.engine import validate_template

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "templates" / "disclosure.json"

log = logging.getLogger(__name__)


class TemplateError(Exception):
    pass


def _hash(part) -> str:
    return hashlib.sha256(json.dumps(part, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def publish(conn, content: dict, source_commit: str) -> int:
    """Publish `content` as a new locked version, unless the latest published version is identical.

    In production CI calls this on merge. Here the app calls it on start with templates/disclosure.json.
    """
    errors = validate_template(content)
    if errors:
        raise TemplateError("Template is not safe to publish:\n- " + "\n- ".join(errors))
    questions_hash, rules_hash = _hash(content["questions"]), _hash(content["rules"])
    with transaction(conn):
        latest = conn.execute(
            "SELECT version, questions_hash, rules_hash FROM template_versions "
            "WHERE status = 'published' ORDER BY version DESC LIMIT 1"
        ).fetchone()
        if latest is not None and (latest["questions_hash"], latest["rules_hash"]) == (questions_hash, rules_hash):
            return latest["version"]
        version = conn.execute("SELECT coalesce(max(version), 0) + 1 FROM template_versions").fetchone()[0]
        conn.execute(
            "INSERT INTO template_versions (version, content, questions_hash, rules_hash, source_commit) "
            "VALUES (?, ?, ?, ?, ?)",
            (version, json.dumps(content), questions_hash, rules_hash, source_commit),
        )
    log.info("published template version %s (questions %s, rules %s)", version, questions_hash[:8], rules_hash[:8])
    return version


def publish_from_file(conn, source_commit: str, path: Path = TEMPLATE_PATH) -> int:
    return publish(conn, json.loads(path.read_text(encoding="utf-8")), source_commit)


def content_of(conn, version: int) -> dict:
    return json.loads(conn.execute("SELECT content FROM template_versions WHERE version = ?", (version,)).fetchone()["content"])
