"""The whole API in one place. Spec with examples: docs/api.md.

Applicant routes (start → answer → resume → submit → transcript) are built: that's the
production-ready slice. Every other route is stubbed with `# TODO: implement` and answers 501,
after the same role check it will have when built.
"""
from flask import Blueprint, current_app, g, request

from app import interviews
from app.auth import require_role
from app.db import get_db
from app.errors import ApiError

bp = Blueprint("api", __name__, url_prefix="/api/v1")


def _today():
    return current_app.config["CLOCK"]().date()


def _own(interview_id: str) -> None:
    """Applicants can only reach their own interviews."""
    if interviews.load(get_db(), interview_id)["applicant_id"] != g.user["id"]:
        raise ApiError(403, "forbidden", "This isn't your interview.")


def _todo():
    raise ApiError(501, "not_implemented", "Designed in docs/api.md; not built in this submission.")


# ---------------------------------------------------------------------------
# Applicant: start to decision (built)
# ---------------------------------------------------------------------------

@bp.post("/interviews")
@require_role("applicant")
def start_interview():
    """Start an interview, pinned to the latest published template version."""
    return interviews.start(get_db(), g.user["id"], _today()), 201


@bp.get("/interviews/<interview_id>")
@require_role("applicant")
def get_interview(interview_id):
    """Resume: the questions that apply now, with saved answers."""
    _own(interview_id)
    return interviews.resume(get_db(), interview_id, _today())


@bp.put("/interviews/<interview_id>/answers/<question_id>")
@require_role("applicant")
def save_answer(interview_id, question_id):
    """Autosave one answer: {"value": ...}. Returns the questions that apply now."""
    _own(interview_id)
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or "value" not in body:
        raise ApiError(400, "bad_request", 'Send a JSON body like {"value": true}.')
    return interviews.save_answer(get_db(), interview_id, question_id, body["value"], _today())


@bp.post("/interviews/<interview_id>/submit")
@require_role("applicant")
def submit_interview(interview_id):
    """Decide and record. Safe to repeat: the same interview always returns the same decision."""
    _own(interview_id)
    return interviews.submit(get_db(), interview_id, _today())


@bp.get("/interviews/<interview_id>/transcript")
@require_role("applicant")
def get_transcript(interview_id):
    """Exactly what was asked and answered, from the frozen decision."""
    _own(interview_id)
    return interviews.transcript(get_db(), interview_id)


# ---------------------------------------------------------------------------
# Underwriter
# ---------------------------------------------------------------------------

@bp.get("/referrals")
@require_role("underwriter")
def list_referrals():
    """Queue, filtered by ?status=open: [{referral_id, interview_id, reasons, created_at}]."""
    # TODO: implement — SELECT from referrals; write an audit_log row.
    _todo()


@bp.get("/referrals/<int:referral_id>")
@require_role("underwriter")
def get_referral(referral_id):
    """The decision's disclosures and every rule result, so the underwriter sees why it was referred."""
    # TODO: implement — join referrals → decisions; write an audit_log row.
    _todo()


@bp.post("/referrals/<int:referral_id>/claim")
@require_role("underwriter")
def claim_referral(referral_id):
    """Take a referral: open → claimed, assigned to the caller. 409 if someone else has it."""
    # TODO: implement — UPDATE ... WHERE status = 'open'; 409 when no row changed.
    _todo()


@bp.post("/referrals/<int:referral_id>/resolve")
@require_role("underwriter")
def resolve_referral(referral_id):
    """{"final_outcome": "APPROVE" | "DECLINE" | "POSTPONE", "notes"}. The system decision is never changed."""
    # TODO: implement — UPDATE referrals (status resolved); write an audit_log row.
    _todo()


# ---------------------------------------------------------------------------
# Support (read-only: there are no write routes)
# ---------------------------------------------------------------------------

@bp.get("/support/interviews")
@require_role("support")
def support_find_interviews():
    """?email=… → the applicant's interviews: id, version, status, dates."""
    # TODO: implement — join users → interviews; write an audit_log row.
    _todo()


@bp.get("/support/interviews/<interview_id>")
@require_role("support")
def support_get_interview(interview_id):
    """The same transcript the applicant sees, plus status."""
    # TODO: implement — interviews.transcript(); write an audit_log row.
    _todo()


# ---------------------------------------------------------------------------
# Ops
# ---------------------------------------------------------------------------

@bp.get("/decisions/<int:decision_id>/explain")
@require_role("ops")
def explain_decision(decision_id):
    """Template version, engine version, as-of date, every rule result with its reason, disclosures."""
    # TODO: implement — read the decisions row; write an audit_log row.
    _todo()


@bp.post("/decisions/<int:decision_id>/replay")
@require_role("ops")
def replay_decision(decision_id):
    """Re-run decide() on the stored version and answers: {stored, replayed, match}. Alert on a mismatch."""
    # TODO: implement — engine.decide(content_of(version), answers from disclosures, as_of); compare outcomes.
    _todo()


# ---------------------------------------------------------------------------
# Business, through CI
# ---------------------------------------------------------------------------

@bp.get("/templates")
@require_role("business", "underwriter", "support", "ops")
def list_templates():
    """Every version: number, hashes, status, dates."""
    # TODO: implement — SELECT from template_versions.
    _todo()


@bp.get("/templates/<int:version>")
@require_role("business", "underwriter", "support", "ops")
def get_template(version):
    """One version's content, hashes and status."""
    # TODO: implement — templates.content_of().
    _todo()


@bp.post("/templates")
@require_role("business")
def publish_template():
    """CI only: {"content", "source_commit"} → 201 with the new version, 422 if validation fails."""
    # TODO: implement — templates.publish(); today the app publishes templates/disclosure.json on start.
    _todo()


@bp.post("/templates/<int:version>/retire")
@require_role("business")
def retire_template(version):
    """{"reason"} → retire the version and supersede its unsubmitted interviews, in one transaction."""
    # TODO: implement — the two UPDATEs at the end of docs/schema.sql; write an audit_log row.
    _todo()
