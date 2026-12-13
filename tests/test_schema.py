"""The database's own guards (docs/schema.sql), tested directly: each one must refuse a bad write."""
import hashlib
import json
import sqlite3
import uuid

import pytest

from app.db import SCHEMA_PATH

QUESTIONS = [{"id": "dob", "type": "date"}, {"id": "tobacco_use", "type": "yes_no"}, {"id": "heart", "type": "yes_no"},
             {"id": "cancer_date", "type": "partial_date"}]
CONTENT = json.dumps({"questions": QUESTIONS, "rules": [{"id": f"R{i}"} for i in range(1, 7)]})
DISCLOSURES = json.dumps([{"question_id": "heart", "text_shown": "Heart condition?", "answer_type": "yes_no", "value": True}])
NOW = "strftime('%Y-%m-%dT%H:%M:%fZ','now')"


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def results(**overrides):
    return json.dumps([{"rule_id": f"R{i}", "result": overrides.get(f"R{i}", "PASS")} for i in range(1, 7)])


@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:", isolation_level=None)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_PATH.read_text())
    conn.execute("INSERT INTO users (id, name, email, role) VALUES (1, 'Sudd', 's@x', 'applicant'), (2, 'Jane', 'j@x', 'underwriter')")
    for version in (7, 8):
        conn.execute("INSERT INTO template_versions (version, content, questions_hash, rules_hash, source_commit) "
                     "VALUES (?, ?, ?, ?, 'abc')", (version, CONTENT, sha(f"q{version}"), sha("r")))
    yield conn
    conn.close()


def new_interview(db, version=8):
    interview_id = str(uuid.uuid4())
    db.execute("INSERT INTO interviews (id, applicant_id, template_version) VALUES (?, 1, ?)", (interview_id, version))
    return interview_id


def add_decision(db, interview_id, version=8, rule_results=None, outcome="REFER", disclosures=DISCLOSURES):
    return db.execute(
        "INSERT INTO decisions (interview_id, template_version, engine_version, as_of, disclosures, rule_results, outcome, request_id) "
        "VALUES (?, ?, '1.0.0', '2026-12-11', ?, ?, ?, 'req')",
        (interview_id, version, disclosures, rule_results or results(R4="REFER"), outcome)).lastrowid


def decided(db):
    interview_id = new_interview(db)
    db.execute("INSERT INTO answers (interview_id, question_id, answer_type, value) VALUES (?, 'heart', 'yes_no', 'true')", (interview_id,))
    decision_id = add_decision(db, interview_id)
    db.execute("INSERT INTO referrals (decision_id, reasons) VALUES (?, '[\"R4\"]')", (decision_id,))
    db.execute(f"UPDATE interviews SET status = 'decided', decided_at = {NOW} WHERE id = ?", (interview_id,))
    return interview_id, decision_id


def refused(db, sql, params=(), message=""):
    with pytest.raises(sqlite3.DatabaseError) as e:
        db.execute(sql, params)
    assert message in str(e.value)


# --- templates ------------------------------------------------------------------------------------

def test_published_templates_are_locked(db):
    refused(db, "UPDATE template_versions SET content = '{\"questions\":[],\"rules\":[]}' WHERE version = 7", message="locked")
    refused(db, "DELETE FROM template_versions WHERE version = 7", message="never deleted")
    refused(db, "INSERT INTO template_versions (version, content, questions_hash, rules_hash, source_commit) "
                "VALUES (9, '{\"questions\": []}', ?, ?, 'x')", (sha("a"), sha("b")), message="CHECK")


def test_retire_is_the_only_change_and_is_one_way(db):
    db.execute(f"UPDATE template_versions SET status = 'retired', retired_at = {NOW} WHERE version = 7")
    refused(db, "UPDATE template_versions SET status = 'published', retired_at = NULL WHERE version = 7", message="locked")
    refused(db, "INSERT INTO interviews (id, applicant_id, template_version) VALUES (?, 1, 7)", (str(uuid.uuid4()),),
            message="published template version")


# --- interviews and answers --------------------------------------------------------------------------

def test_an_interview_stays_pinned(db):
    interview_id = new_interview(db)
    refused(db, "UPDATE interviews SET template_version = 7 WHERE id = ?", (interview_id,), message="pinned")


def test_a_superseded_interview_cannot_reopen(db):
    interview_id = new_interview(db)
    db.execute("UPDATE interviews SET status = 'superseded' WHERE id = ?", (interview_id,))
    refused(db, "UPDATE interviews SET status = 'in_progress' WHERE id = ?", (interview_id,), message="superseded")


@pytest.mark.parametrize("question_id, answer_type, value, message", [
    ("heart", "yes_no", '"yes"', "CHECK"),
    ("dob", "date", '"11/09/1994"', "CHECK"),
    ("tobaco_use", "yes_no", "true", "pinned version"),  # typo: not a question in v8
    ("heart", "free_text", '"yes"', "pinned version"),   # type differs from the template
])
def test_answers_must_match_the_pinned_template(db, question_id, answer_type, value, message):
    interview_id = new_interview(db)
    refused(db, "INSERT INTO answers (interview_id, question_id, answer_type, value) VALUES (?, ?, ?, ?)",
            (interview_id, question_id, answer_type, value), message=message)


def test_typed_answers_and_upserts_are_accepted(db):
    interview_id = new_interview(db)
    sql = "INSERT INTO answers (interview_id, question_id, answer_type, value) VALUES (?, ?, ?, ?)"
    db.execute(sql, (interview_id, "cancer_date", "partial_date", '{"unknown": true}'))
    db.execute(sql + " ON CONFLICT (interview_id, question_id) DO UPDATE SET value = excluded.value",
               (interview_id, "cancer_date", "partial_date", '{"year": 2020}'))
    assert db.execute("SELECT value FROM answers").fetchone()[0] == '{"year": 2020}'


# --- decisions ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("version, rule_results, outcome, disclosures, message", [
    (8, json.dumps([{"rule_id": "R1", "result": "PASS"}]), "APPROVE", DISCLOSURES, "every rule"),
    (8, json.dumps([{"rule_id": "R1", "result": "PASS"}] * 6), "APPROVE", DISCLOSURES, "every rule"),
    (8, results(R4="REFER"), "APPROVE", DISCLOSURES, "does not match"),  # a wrong APPROVE
    (8, results(R3="SKIPPED"), "APPROVE", DISCLOSURES, "SKIPPED"),
    (8, results(R2="MAYBE"), "APPROVE", DISCLOSURES, "unknown rule result"),
    (7, results(R4="REFER"), "REFER", DISCLOSURES, "FOREIGN KEY"),  # not the interview's pinned version
    (8, results(R4="REFER"), "REFER", json.dumps([{"question_id": "x", "answer_type": "yes_no", "value": True}]), "every disclosure"),
])
def test_bad_decisions_are_refused(db, version, rule_results, outcome, disclosures, message):
    interview_id = new_interview(db)
    with pytest.raises(sqlite3.DatabaseError) as e:
        add_decision(db, interview_id, version, rule_results, outcome, disclosures)
    assert message in str(e.value)


def test_a_knockout_decline_may_skip_rules(db):
    rule_results = json.dumps([{"rule_id": "R1", "result": "DECLINE"}] + [{"rule_id": f"R{i}", "result": "SKIPPED"} for i in range(2, 7)])
    add_decision(db, new_interview(db), rule_results=rule_results, outcome="DECLINE")


def test_decided_means_frozen(db):
    interview_id, decision_id = decided(db)
    refused(db, "UPDATE decisions SET outcome = 'APPROVE' WHERE id = ?", (decision_id,), message="append-only")
    refused(db, "DELETE FROM decisions WHERE id = ?", (decision_id,), message="append-only")
    refused(db, "UPDATE answers SET value = 'false' WHERE interview_id = ?", (interview_id,), message="in progress")
    refused(db, "DELETE FROM interviews WHERE id = ?", (interview_id,), message="decided and frozen")
    with pytest.raises(sqlite3.DatabaseError):
        add_decision(db, interview_id)  # a second decision for the same interview


# --- referrals and audit ------------------------------------------------------------------------------------

def test_referrals_only_for_refer_and_frozen_once_resolved(db):
    _, decision_id = decided(db)
    db.execute(f"UPDATE referrals SET status = 'resolved', assigned_to = 2, final_outcome = 'APPROVE', resolved_at = {NOW}")
    refused(db, "UPDATE referrals SET final_outcome = 'DECLINE'", message="frozen")
    refused(db, "DELETE FROM referrals", message="never deleted")
    knockout = json.dumps([{"rule_id": "R1", "result": "DECLINE"}] + [{"rule_id": f"R{i}", "result": "SKIPPED"} for i in range(2, 7)])
    decline_id = add_decision(db, new_interview(db), rule_results=knockout, outcome="DECLINE")
    refused(db, "INSERT INTO referrals (decision_id, reasons) VALUES (?, '[]')", (decline_id,), message="only REFER")


def test_the_audit_log_is_append_only(db):
    db.execute("INSERT INTO audit_log (actor_id, action, interview_id, request_id) VALUES (2, 'view_referral', 'x', 'req')")
    refused(db, "UPDATE audit_log SET action = 'x'", message="append-only")
    refused(db, "DELETE FROM audit_log", message="append-only")


def test_cleanup_deletes_stale_drafts_and_their_answers_but_never_decisions(db):
    decided(db)
    stale = str(uuid.uuid4())
    db.execute("INSERT INTO interviews (id, applicant_id, template_version, last_activity_at) "
               "VALUES (?, 1, 8, strftime('%Y-%m-%dT%H:%M:%fZ','now','-31 days'))", (stale,))
    db.execute("INSERT INTO answers (interview_id, question_id, answer_type, value) VALUES (?, 'heart', 'yes_no', 'false')", (stale,))
    deleted = db.execute("DELETE FROM interviews WHERE status <> 'decided' "
                         "AND last_activity_at < strftime('%Y-%m-%dT%H:%M:%fZ','now','-30 days')").rowcount
    assert deleted == 1
    assert db.execute("SELECT count(*) FROM answers WHERE interview_id = ?", (stale,)).fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 1
