"""The applicant flow through the API, end to end, against a real SQLite database file."""
import copy
import json
import sqlite3

import pytest

from app import interviews
from app.db import get_db
from app.engine import Decision
from app.templates import publish
from tests.conftest import APPLICANT, load_template

BASE = [("full_name", "Sudd Example"), ("dob", "1991-06-15"), ("tobacco_use", False), ("heart", False),
        ("cancer", False), ("hospital", False), ("occupation", "office or retail")]


def start(client) -> dict:
    res = client.post("/api/v1/interviews", headers=APPLICANT)
    assert res.status_code == 201, res.json
    return res.json


def answer(client, interview_id, question_id, value, status=200) -> dict:
    res = client.put(f"/api/v1/interviews/{interview_id}/answers/{question_id}", json={"value": value}, headers=APPLICANT)
    assert res.status_code == status, res.json
    return res.json


def submit(client, interview_id):
    return client.post(f"/api/v1/interviews/{interview_id}/submit", headers=APPLICANT)


def started_with(client, answers=BASE) -> str:
    interview_id = start(client)["interview_id"]
    for question_id, value in answers:
        answer(client, interview_id, question_id, value)
    return interview_id


@pytest.fixture
def db(app):
    conn = sqlite3.connect(app.config["DATABASE_URL"].removeprefix("sqlite:///"))
    conn.row_factory = sqlite3.Row
    yield conn
    conn.close()


def ids(state) -> list[str]:
    return [q["id"] for q in state["questions"]]


# --- start, answer, resume ---------------------------------------------------------------

def test_start_pins_the_latest_version_and_shows_the_first_questions(client):
    state = start(client)
    assert state["template_version"] == 1 and state["status"] == "in_progress" and state["knockout"] is False
    assert ids(state) == ["full_name", "dob", "tobacco_use", "heart", "cancer", "hospital", "occupation", "anything_else"]
    assert all(q["answer"] is None for q in state["questions"])


def test_a_follow_up_appears_and_is_deleted_when_its_parent_changes(client, db):
    interview_id = start(client)["interview_id"]
    assert "tobacco_freq" in ids(answer(client, interview_id, "tobacco_use", True))
    answer(client, interview_id, "tobacco_freq", "daily")
    assert "tobacco_freq" not in ids(answer(client, interview_id, "tobacco_use", False))
    assert db.execute("SELECT count(*) FROM answers WHERE question_id = 'tobacco_freq'").fetchone()[0] == 0
    follow_up = next(q for q in answer(client, interview_id, "tobacco_use", True)["questions"] if q["id"] == "tobacco_freq")
    assert follow_up["answer"] is None  # comes back empty, never pre-filled with a stale answer


def test_resume_returns_every_saved_answer(client):
    interview_id = started_with(client)
    state = client.get(f"/api/v1/interviews/{interview_id}", headers=APPLICANT).json
    assert {q["id"]: q["answer"] for q in state["questions"] if q["answer"] is not None} == dict(BASE)


@pytest.mark.parametrize("question_id, value, status, code", [
    ("tobacco_use", "yes", 422, "invalid_answer"),
    ("dob", "2030-01-01", 422, "invalid_answer"),
    ("no_such_question", True, 404, "unknown_question"),
    ("tobacco_freq", "daily", 422, "not_applicable"),  # tobacco_use not answered yes
])
def test_bad_answers_are_refused(client, question_id, value, status, code):
    interview_id = start(client)["interview_id"]
    assert answer(client, interview_id, question_id, value, status)["error"]["code"] == code


def test_a_body_without_a_value_is_a_bad_request(client):
    interview_id = start(client)["interview_id"]
    res = client.put(f"/api/v1/interviews/{interview_id}/answers/heart", data="not json", headers=APPLICANT)
    assert res.status_code == 400 and res.json["error"]["code"] == "bad_request"


# --- submit --------------------------------------------------------------------------------

def test_submit_records_the_decision_every_rule_and_every_disclosure_in_one_go(client, db):
    interview_id = started_with(client, BASE + [("tobacco_use", True), ("tobacco_freq", "daily"),
                                                ("heart", True), ("heart_conditions", ["arrhythmia"])])
    res = submit(client, interview_id)
    assert res.status_code == 200
    assert res.json["outcome"] == "REFER" and res.json["message"] == "An underwriter will review your application."

    row = db.execute("SELECT * FROM decisions WHERE interview_id = ?", (interview_id,)).fetchone()
    results = json.loads(row["rule_results"])
    assert [r["rule_id"] for r in results] == ["R1", "R2", "R3", "R4", "R5", "R6"]
    assert {r["rule_id"]: r["result"] for r in results}["R4"] == "REFER"
    assert (row["template_version"], row["engine_version"], row["as_of"]) == (1, "1.0.0", "2026-12-11")
    assert [d["question_id"] for d in json.loads(row["disclosures"])] == [
        "full_name", "dob", "tobacco_use", "tobacco_freq", "heart", "heart_conditions",
        "cancer", "hospital", "occupation", "anything_else"]
    assert json.loads(db.execute("SELECT reasons FROM referrals WHERE decision_id = ?", (row["id"],)).fetchone()[0]) == ["R4"]
    assert db.execute("SELECT status FROM interviews WHERE id = ?", (interview_id,)).fetchone()[0] == "decided"


def test_submitting_twice_returns_the_same_decision(client, db):
    interview_id = started_with(client)
    first, second = submit(client, interview_id).json, submit(client, interview_id).json
    assert first == second and first["outcome"] == "APPROVE"
    assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 1


def test_missing_answers_are_listed_and_nothing_is_recorded(client, db):
    interview_id = started_with(client, BASE[:5])
    res = submit(client, interview_id)
    assert res.status_code == 422
    assert res.json["error"]["details"]["missing"] == ["hospital", "occupation"]
    assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 0


def test_answers_are_frozen_after_submit(client):
    interview_id = started_with(client)
    submit(client, interview_id)
    assert answer(client, interview_id, "heart", True, 409)["error"]["code"] == "already_submitted"


def test_the_transcript_is_exactly_what_was_asked_and_answered(client):
    interview_id = started_with(client, BASE + [("anything_else", "None")])
    assert client.get(f"/api/v1/interviews/{interview_id}/transcript", headers=APPLICANT).status_code == 409
    submit(client, interview_id)
    transcript = client.get(f"/api/v1/interviews/{interview_id}/transcript", headers=APPLICANT).json
    texts = {q["id"]: q["text"] for q in load_template()["questions"]}
    assert [(d["question_id"], d["text_shown"]) for d in transcript["disclosures"]] == [
        (qid, texts[qid]) for qid in ["full_name", "dob", "tobacco_use", "heart", "cancer", "hospital",
                                      "occupation", "anything_else"]]
    assert transcript["disclosures"][-1]["answer"] == "None" and transcript["outcome"] == "APPROVE"


def test_a_knockout_ends_early_and_a_corrected_date_brings_the_answers_back(client):
    interview_id = started_with(client)
    state = answer(client, interview_id, "dob", "2010-01-01")  # typo: makes the applicant 16
    assert state["knockout"] is True and ids(state) == ["full_name", "dob"]
    assert answer(client, interview_id, "occupation", "healthcare", 422)["error"]["code"] == "not_applicable"
    state = answer(client, interview_id, "dob", "1991-06-15")  # fixed before submitting
    assert state["knockout"] is False
    assert next(q for q in state["questions"] if q["id"] == "occupation")["answer"] == "office or retail"


def test_a_knockout_submits_as_decline_with_rules_not_reached_skipped(client, db):
    interview_id = started_with(client, [("full_name", "Sudd Example"), ("dob", "2010-01-01")])
    assert submit(client, interview_id).json["outcome"] == "DECLINE"
    results = json.loads(db.execute("SELECT rule_results FROM decisions").fetchone()[0])
    assert [r["result"] for r in results] == ["DECLINE"] + ["SKIPPED"] * 5


# --- versions ---------------------------------------------------------------------------------

def test_publishing_a_new_version_does_not_touch_an_interview_in_progress(app, client, db):
    interview_id = started_with(client, BASE[:3])
    reworded = copy.deepcopy(load_template())
    reworded["questions"][1]["text"] = "Please enter your date of birth."
    with app.app_context():
        assert publish(get_db(), reworded, "test") == 2

    for question_id, value in BASE[3:]:
        answer(client, interview_id, question_id, value)
    submit(client, interview_id)
    transcript = client.get(f"/api/v1/interviews/{interview_id}/transcript", headers=APPLICANT).json
    assert transcript["template_version"] == 1
    assert transcript["disclosures"][1]["text_shown"] == "What is your date of birth?"
    assert start(client)["template_version"] == 2


def test_an_interview_on_a_retired_version_must_restart(client, db):
    interview_id = started_with(client, BASE[:2])
    db.execute("BEGIN")  # the retire operation from docs/schema.sql
    db.execute("UPDATE template_versions SET status = 'retired', retired_at = '2026-12-11T18:00:00Z' WHERE version = 1")
    db.execute("UPDATE interviews SET status = 'superseded' WHERE template_version = 1 AND status = 'in_progress'")
    db.execute("COMMIT")
    for res in (client.get(f"/api/v1/interviews/{interview_id}", headers=APPLICANT),
                client.put(f"/api/v1/interviews/{interview_id}/answers/heart", json={"value": True}, headers=APPLICANT),
                submit(client, interview_id)):
        assert res.status_code == 409 and res.json["error"]["details"] == {"superseded": True}


# --- failure: nothing half-saved ------------------------------------------------------------------

def test_a_decision_missing_a_rule_is_never_saved(client, db, monkeypatch):
    interview_id = started_with(client)
    real = interviews.decide
    monkeypatch.setattr(interviews, "decide", lambda *a: Decision("APPROVE", real(*a).rule_results[:5], real(*a).disclosures))
    res = submit(client, interview_id)
    assert res.status_code == 500 and res.json["error"]["message"] == "Something went wrong. Nothing was saved."
    assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 0
    assert db.execute("SELECT status FROM interviews").fetchone()[0] == "in_progress"

    monkeypatch.setattr(interviews, "decide", real)
    assert submit(client, interview_id).json["outcome"] == "APPROVE"  # nothing lost; the applicant can retry


def test_the_database_refuses_a_wrong_approve_even_if_the_code_produced_one(client, db, monkeypatch):
    interview_id = started_with(client, BASE + [("occupation", "explosives")])
    real = interviews.decide
    monkeypatch.setattr(interviews, "decide", lambda *a: Decision("APPROVE", real(*a).rule_results, real(*a).disclosures))
    assert submit(client, interview_id).status_code == 500
    assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 0


# --- who can call what ----------------------------------------------------------------------------

def test_applicants_only_reach_their_own_interviews(client, db):
    interview_id = started_with(client, BASE[:1])
    db.execute("INSERT INTO users (id, name, email, role) VALUES (6, 'Someone Else', 'else@example.com', 'applicant')")
    db.commit()
    res = client.get(f"/api/v1/interviews/{interview_id}", headers={"X-User-Id": "6"})
    assert res.status_code == 403


@pytest.mark.parametrize("headers, status", [({}, 401), ({"X-User-Id": "99"}, 401), ({"X-User-Id": "abc"}, 401),
                                             ({"X-User-Id": "2"}, 403)])
def test_starting_needs_a_known_applicant(client, headers, status):
    assert client.post("/api/v1/interviews", headers=headers).status_code == status


@pytest.mark.parametrize("method, path, user", [
    ("GET", "/api/v1/referrals", "2"), ("GET", "/api/v1/referrals/1", "2"),
    ("POST", "/api/v1/referrals/1/claim", "2"), ("POST", "/api/v1/referrals/1/resolve", "2"),
    ("GET", "/api/v1/support/interviews", "3"), ("GET", "/api/v1/support/interviews/x", "3"),
    ("GET", "/api/v1/decisions/1/explain", "4"), ("POST", "/api/v1/decisions/1/replay", "4"),
    ("GET", "/api/v1/templates", "4"), ("GET", "/api/v1/templates/1", "4"),
    ("POST", "/api/v1/templates", "5"), ("POST", "/api/v1/templates/1/retire", "5"),
])
def test_every_designed_route_exists_and_checks_roles_before_its_stub(client, method, path, user):
    assert client.open(path, method=method, headers={"X-User-Id": "1"}).status_code == 403
    res = client.open(path, method=method, headers={"X-User-Id": user})
    assert res.status_code == 501 and res.json["error"]["code"] == "not_implemented"


def test_errors_are_json_and_carry_the_request_id(client):
    res = client.get("/api/v1/nope", headers={"X-Request-Id": "req-123"})
    assert res.status_code == 404
    assert res.headers["X-Request-Id"] == "req-123" and res.json["request_id"] == "req-123"


def test_concurrent_submits_record_exactly_one_decision(app, db):
    from concurrent.futures import ThreadPoolExecutor

    interview_id = started_with(app.test_client())
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(lambda _: submit(app.test_client(), interview_id), range(8)))
    assert {r.status_code for r in responses} == {200}
    assert len({r.json["decision_id"] for r in responses}) == 1
    assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 1


def test_oversized_bodies_are_refused(client):
    interview_id = start(client)["interview_id"]
    res = client.put(f"/api/v1/interviews/{interview_id}/answers/anything_else",
                     json={"value": "x" * 70_000}, headers=APPLICANT)
    assert res.status_code == 413


def test_a_stored_answer_that_is_no_longer_valid_is_refused_at_submit(client, db):
    interview_id = started_with(client)
    db.execute("UPDATE answers SET value = '\"1850-01-01\"' WHERE question_id = 'dob'")  # passes the column check, fails the rules
    db.commit()
    res = submit(client, interview_id)
    assert res.status_code == 422 and res.json["error"]["details"] == {"question_id": "dob"}
    assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 0


def test_an_unknown_interview_is_not_found(client):
    assert client.get("/api/v1/interviews/no-such-id", headers=APPLICANT).status_code == 404


def test_a_busy_database_asks_the_caller_to_retry(client, monkeypatch):
    interview_id = start(client)["interview_id"]

    def locked(*_):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(interviews, "submit", locked)
    res = submit(client, interview_id)
    assert res.status_code == 503 and res.json["error"]["code"] == "busy"
