"""A disclosure interview: start, autosave, resume, submit and transcript.

Submit is the production-ready slice: it re-reads everything under the write lock, refuses to
decide on incomplete or invalid answers, runs every rule, and records the decision, any referral
and the interview's new status in one transaction. Submitting again returns the same decision.
"""
import json
import logging
import uuid
from datetime import date

from flask import g

from app.db import transaction
from app.engine import (ENGINE_VERSION, InvalidAnswer, MissingAnswers, applicable_questions, decide,
                        reason_codes, validate_answer, visible_ids, walk)
from app.errors import ApiError
from app.templates import content_of

log = logging.getLogger(__name__)

MESSAGES = {
    "APPROVE": "You're approved.",
    "DECLINE": "We can't offer cover based on your answers.",
    "POSTPONE": "We can't decide yet. You can apply again later.",
    "REFER": "An underwriter will review your application.",
}
NOW = "strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"


def load(conn, interview_id: str):
    row = conn.execute("SELECT * FROM interviews WHERE id = ?", (interview_id,)).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "No such interview.")
    return row


def start(conn, applicant_id: int, today: date) -> dict:
    interview_id = str(uuid.uuid4())
    with transaction(conn):
        # The pin: the latest published version at this moment, for the life of the interview.
        conn.execute(
            "INSERT INTO interviews (id, applicant_id, template_version) "
            "SELECT ?, ?, max(version) FROM template_versions WHERE status = 'published'",
            (interview_id, applicant_id),
        )
    interview = load(conn, interview_id)
    return _state(interview, content_of(conn, interview["template_version"]), {}, today)


def resume(conn, interview_id: str, today: date) -> dict:
    interview = load(conn, interview_id)
    _require_open(interview, allow_decided=True)
    return _state(interview, content_of(conn, interview["template_version"]), _answers(conn, interview_id), today)


def save_answer(conn, interview_id: str, question_id: str, value, today: date) -> dict:
    with transaction(conn):
        interview = load(conn, interview_id)
        _require_open(interview)
        content = content_of(conn, interview["template_version"])
        question = next((q for q in content["questions"] if q["id"] == question_id), None)
        if question is None:
            raise ApiError(404, "unknown_question", "This interview has no such question.")
        answers = _answers(conn, interview_id)
        if question_id not in {q["id"] for q in applicable_questions(content, answers, today)}:
            raise ApiError(422, "not_applicable", "This question doesn't apply given your earlier answers.",
                           {"question_id": question_id})
        try:
            validate_answer(question, value, today)
        except InvalidAnswer as e:
            raise ApiError(422, "invalid_answer", str(e), {"question_id": question_id}) from None

        conn.execute(
            "INSERT INTO answers (interview_id, question_id, answer_type, value) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (interview_id, question_id) DO UPDATE SET "
            f"answer_type = excluded.answer_type, value = excluded.value, updated_at = {NOW}",
            (interview_id, question_id, question["type"], json.dumps(value)),
        )
        answers[question_id] = value
        # Follow-ups whose parent answer changed no longer apply: delete them so they can't come back stale.
        hidden = set(answers) - visible_ids(content, answers, today)
        conn.executemany("DELETE FROM answers WHERE interview_id = ? AND question_id = ?",
                         [(interview_id, q) for q in sorted(hidden)])
        conn.execute(f"UPDATE interviews SET last_activity_at = {NOW} WHERE id = ?", (interview_id,))
    return _state(interview, content, {q: v for q, v in answers.items() if q not in hidden}, today)


def submit(conn, interview_id: str, today: date) -> dict:
    with transaction(conn):  # under the write lock: no answer can change between reading and recording
        interview = load(conn, interview_id)
        if interview["status"] == "decided":
            return _decision_response(conn, interview_id)  # the same submit again gets the same decision
        _require_open(interview)
        content = content_of(conn, interview["template_version"])
        answers = _answers(conn, interview_id)

        for question in applicable_questions(content, answers, today):  # stored answers are checked again, as of today
            if answers.get(question["id"]) is not None:
                try:
                    validate_answer(question, answers[question["id"]], today)
                except InvalidAnswer as e:
                    raise ApiError(422, "invalid_answer", str(e), {"question_id": question["id"]}) from None
        try:
            decision = decide(content, answers, today)
        except MissingAnswers as e:
            raise ApiError(422, "missing_answers", "Some questions still need an answer.", {"missing": e.missing}) from None

        expected = [r["id"] for r in content["rules"]]
        if [r["rule_id"] for r in decision.rule_results] != expected:  # the database checks this too
            log.critical("decision for %s is missing rule results; nothing saved", interview_id)
            raise RuntimeError("decision does not cover every rule")

        decision_id = conn.execute(
            "INSERT INTO decisions (interview_id, template_version, engine_version, as_of, disclosures, "
            "rule_results, outcome, request_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (interview_id, interview["template_version"], ENGINE_VERSION, today.isoformat(),
             json.dumps(decision.disclosures), json.dumps(decision.rule_results), decision.outcome,
             g.get("request_id") or "none"),
        ).lastrowid
        if decision.outcome == "REFER":
            reasons = [r["rule_id"] for r in decision.rule_results if r["result"] == "REFER"]
            conn.execute("INSERT INTO referrals (decision_id, reasons) VALUES (?, ?)", (decision_id, json.dumps(reasons)))
        conn.execute(f"UPDATE interviews SET status = 'decided', decided_at = {NOW} WHERE id = ?", (interview_id,))

    log.info("decision %s recorded: interview %s, template v%s, engine %s, outcome %s, reasons %s",
             decision_id, interview_id, interview["template_version"], ENGINE_VERSION, decision.outcome,
             reason_codes(decision.rule_results))
    return _decision_response(conn, interview_id)


def transcript(conn, interview_id: str) -> dict:
    """Exactly what was asked and answered, from the frozen decision, never from the current template."""
    row = conn.execute(
        "SELECT d.template_version, d.disclosures, d.outcome, i.decided_at FROM decisions d "
        "JOIN interviews i ON i.id = d.interview_id WHERE d.interview_id = ?",
        (interview_id,),
    ).fetchone()
    if row is None:
        raise ApiError(409, "not_submitted", "The transcript is available after you submit.")
    disclosures = []
    for d in json.loads(row["disclosures"]):
        item = {"question_id": d["question_id"], "text_shown": d["text_shown"], "answer": d["value"]}
        if "options_shown" in d:
            item["options_shown"] = d["options_shown"]
        disclosures.append(item)
    return {"interview_id": interview_id, "template_version": row["template_version"],
            "submitted_at": row["decided_at"], "disclosures": disclosures, "outcome": row["outcome"]}


def _require_open(interview, allow_decided: bool = False) -> None:
    if interview["status"] == "decided" and not allow_decided:
        raise ApiError(409, "already_submitted", "This interview has been submitted and can't change.")
    if interview["status"] == "superseded":
        raise ApiError(409, "superseded", "This version of the questions was withdrawn. Please start again.",
                       {"superseded": True})


def _answers(conn, interview_id: str) -> dict:
    rows = conn.execute("SELECT question_id, value FROM answers WHERE interview_id = ?", (interview_id,))
    return {row["question_id"]: json.loads(row["value"]) for row in rows}


def _state(interview, content: dict, answers: dict, today: date) -> dict:
    questions, stop = walk(content, answers, today)
    return {
        "interview_id": interview["id"],
        "template_version": interview["template_version"],
        "status": interview["status"],
        "knockout": stop is not None,
        "questions": [_question_view(q, answers.get(q["id"])) for q in questions],
    }


def _question_view(question: dict, answer) -> dict:
    view = {"id": question["id"], "type": question["type"], "text": question["text"],
            "required": question.get("required", True), "answer": answer}
    if "options" in question:
        view["options"] = question["options"]
    return view


def _decision_response(conn, interview_id: str) -> dict:
    row = conn.execute("SELECT id, outcome FROM decisions WHERE interview_id = ?", (interview_id,)).fetchone()
    return {"interview_id": interview_id, "decision_id": row["id"], "outcome": row["outcome"],
            "message": MESSAGES[row["outcome"]]}
