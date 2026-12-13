-- Disclosure interview: database schema (SQLite 3.38+; the app loads this through db.py)
-- The production target, with the same guarantees, is schema.postgres.sql.
--
-- The database itself enforces the guarantees in discovery.md, not just the app:
--   * A published template version never changes. Only published -> retired is allowed.
--   * An interview is pinned to one version for life, and only a published version can be pinned.
--   * Answers must match a question in the pinned version, with the same type, and freeze once decided.
--   * One decision per interview, written once, never updated or deleted.
--   * A decision must hold a result for every rule of its version, and its outcome must match the results.
--   * Audit rows are append-only.
--
-- SQLite notes:
--   * Foreign keys only work with PRAGMA foreign_keys = ON, which db.connect() sets on every connection.
--   * JSON is stored as TEXT and checked with SQLite's JSON functions.
--   * Ids for interviews are uuid4 strings made by the app. Timestamps are ISO 8601 UTC text.

BEGIN;

-- ---------------------------------------------------------------------------
-- Users
-- ---------------------------------------------------------------------------
CREATE TABLE users (
  id          INTEGER PRIMARY KEY,
  name        TEXT NOT NULL,
  email       TEXT NOT NULL UNIQUE,
  role        TEXT NOT NULL CHECK (role IN ('applicant', 'business', 'underwriter', 'support', 'ops')),
  created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

-- ---------------------------------------------------------------------------
-- Template versions: questions + rules in one JSON document, one number.
-- content = {"questions": [{"id", "type", "text", "options"?, "show_if"?}, ...],
--            "rules":     [{"id", "outcome", "when"}, ...]}
-- ---------------------------------------------------------------------------
CREATE TABLE template_versions (
  version         INTEGER PRIMARY KEY CHECK (version > 0),
  content         TEXT NOT NULL CHECK (json_valid(content)
                    AND coalesce(json_type(content, '$.questions'), '') = 'array'
                    AND coalesce(json_type(content, '$.rules'), '') = 'array'),
  questions_hash  TEXT NOT NULL CHECK (length(questions_hash) = 64 AND questions_hash NOT GLOB '*[^0-9a-f]*'),
  rules_hash      TEXT NOT NULL CHECK (length(rules_hash) = 64 AND rules_hash NOT GLOB '*[^0-9a-f]*'),
  source_commit   TEXT NOT NULL,  -- git SHA of the merged PR
  status          TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('published', 'retired')),
  published_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  retired_at      TEXT,
  CHECK ((status = 'retired') = (retired_at IS NOT NULL))
);

-- ---------------------------------------------------------------------------
-- Interviews: one row per applicant session. template_version is the pin.
-- ---------------------------------------------------------------------------
CREATE TABLE interviews (
  id                TEXT NOT NULL PRIMARY KEY CHECK (length(id) = 36),  -- uuid4 from the app
  applicant_id      INTEGER NOT NULL REFERENCES users (id),
  template_version  INTEGER NOT NULL REFERENCES template_versions (version),
  status            TEXT NOT NULL DEFAULT 'in_progress'
                    CHECK (status IN ('in_progress', 'decided', 'superseded')),  -- superseded = its version was retired
  started_at        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  last_activity_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  decided_at        TEXT,
  UNIQUE (id, template_version),  -- lets a decision reference (interview, version) as one key
  CHECK ((status = 'decided') = (decided_at IS NOT NULL))
);
CREATE INDEX interviews_applicant_idx ON interviews (applicant_id);
CREATE INDEX interviews_cleanup_idx   ON interviews (last_activity_at) WHERE status <> 'decided';

-- ---------------------------------------------------------------------------
-- Answers: the current value of each answer while the interview is open (autosave = upsert).
-- Typed values as JSON text:
--   yes_no true | single_select "daily" | multi_select ["angina"] | date "1994-09-11"
--   partial_date {"year": 2021, "month": 3} or {"unknown": true} | numeric 42 | free_text "..."
-- ---------------------------------------------------------------------------
CREATE TABLE answers (
  interview_id  TEXT NOT NULL REFERENCES interviews (id) ON DELETE CASCADE,
  question_id   TEXT NOT NULL,
  answer_type   TEXT NOT NULL CHECK (answer_type IN
                ('yes_no', 'single_select', 'multi_select', 'date', 'partial_date', 'numeric', 'free_text')),
  value         TEXT NOT NULL CHECK (json_valid(value)),
  updated_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  PRIMARY KEY (interview_id, question_id),
  CHECK (CASE answer_type
           WHEN 'yes_no'        THEN json_type(value) IN ('true', 'false')
           WHEN 'single_select' THEN json_type(value) = 'text'
           WHEN 'free_text'     THEN json_type(value) = 'text'
           WHEN 'multi_select'  THEN json_type(value) = 'array'
           WHEN 'numeric'       THEN json_type(value) IN ('integer', 'real')
           WHEN 'date'          THEN json_type(value) = 'text'
                                     AND json_extract(value, '$') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
           WHEN 'partial_date'  THEN json_type(value) = 'object'
         END)
);

-- ---------------------------------------------------------------------------
-- Decisions: written once at submit, never changed.
-- disclosures  = every applicable question as shown + its answer:
--                [{"question_id", "text_shown", "options_shown"?, "answer_type", "value"}, ...]
-- rule_results = one entry per rule of the version:
--                [{"rule_id": "R4", "result": "REFER", "reason": "daily tobacco + heart condition"}, ...]
-- ---------------------------------------------------------------------------
CREATE TABLE decisions (
  id                INTEGER PRIMARY KEY,
  interview_id      TEXT NOT NULL UNIQUE,  -- one decision per interview, so a retried submit can't create a second
  template_version  INTEGER NOT NULL,
  engine_version    TEXT NOT NULL,         -- git SHA of the decide() code that ran
  as_of             TEXT NOT NULL CHECK (as_of GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
  disclosures       TEXT NOT NULL CHECK (json_valid(disclosures) AND json_type(disclosures) = 'array'
                                         AND json_array_length(disclosures) > 0),
  rule_results      TEXT NOT NULL CHECK (json_valid(rule_results) AND json_type(rule_results) = 'array'),
  outcome           TEXT NOT NULL CHECK (outcome IN ('APPROVE', 'DECLINE', 'POSTPONE', 'REFER')),
  request_id        TEXT NOT NULL,
  decided_at        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  -- the decision must use the interview's pinned version: versions are never mixed
  FOREIGN KEY (interview_id, template_version) REFERENCES interviews (id, template_version)
);

-- ---------------------------------------------------------------------------
-- Referrals: the underwriter queue. The underwriter's outcome lives here,
-- so the system decision is never edited.
-- ---------------------------------------------------------------------------
CREATE TABLE referrals (
  id             INTEGER PRIMARY KEY,
  decision_id    INTEGER NOT NULL UNIQUE REFERENCES decisions (id),
  reasons        TEXT NOT NULL CHECK (json_valid(reasons) AND json_type(reasons) = 'array'),  -- rule ids that said REFER
  status         TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'claimed', 'resolved')),
  assigned_to    INTEGER REFERENCES users (id),
  final_outcome  TEXT CHECK (final_outcome IN ('APPROVE', 'DECLINE', 'POSTPONE')),
  notes          TEXT,
  created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  resolved_at    TEXT,
  CHECK (status = 'open' OR assigned_to IS NOT NULL),
  CHECK ((status = 'resolved') = (final_outcome IS NOT NULL AND resolved_at IS NOT NULL))
);
CREATE INDEX referrals_queue_idx ON referrals (status, created_at);

-- ---------------------------------------------------------------------------
-- Audit log: who looked at or did what. Append-only.
-- ---------------------------------------------------------------------------
CREATE TABLE audit_log (
  id            INTEGER PRIMARY KEY,
  at            TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  actor_id      INTEGER NOT NULL REFERENCES users (id),
  action        TEXT NOT NULL,  -- view_transcript, view_referral, resolve_referral, replay, publish, retire
  interview_id  TEXT,           -- no FK: the log outlives deleted drafts
  request_id    TEXT NOT NULL,
  details       TEXT CHECK (details IS NULL OR json_valid(details))
);
CREATE INDEX audit_log_interview_idx ON audit_log (interview_id);

-- ===========================================================================
-- Guards
-- ===========================================================================

-- Decisions and audit rows: no UPDATE, no DELETE, ever.
CREATE TRIGGER decisions_no_update BEFORE UPDATE ON decisions
BEGIN SELECT RAISE(ABORT, 'decisions rows are append-only'); END;
CREATE TRIGGER decisions_no_delete BEFORE DELETE ON decisions
BEGIN SELECT RAISE(ABORT, 'decisions rows are append-only'); END;
CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log rows are append-only'); END;
CREATE TRIGGER audit_log_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log rows are append-only'); END;

-- Template versions: locked once published; only published -> retired; never deleted.
CREATE TRIGGER template_versions_no_delete BEFORE DELETE ON template_versions
BEGIN SELECT RAISE(ABORT, 'template versions are never deleted (replay needs them)'); END;

CREATE TRIGGER template_versions_locked BEFORE UPDATE ON template_versions
WHEN NEW.version IS NOT OLD.version
  OR NEW.content IS NOT OLD.content
  OR NEW.questions_hash IS NOT OLD.questions_hash
  OR NEW.rules_hash IS NOT OLD.rules_hash
  OR NEW.source_commit IS NOT OLD.source_commit
  OR NEW.published_at IS NOT OLD.published_at
  OR NOT (OLD.status = 'published' AND NEW.status = 'retired')
BEGIN SELECT RAISE(ABORT, 'template version is locked; only published -> retired is allowed'); END;

-- Interviews: start only on a published version; the pin never changes; decided means frozen.
CREATE TRIGGER interviews_start_on_published BEFORE INSERT ON interviews
WHEN (SELECT status FROM template_versions WHERE version = NEW.template_version) IS NOT 'published'
BEGIN SELECT RAISE(ABORT, 'interviews can only start on a published template version'); END;

CREATE TRIGGER interviews_frozen BEFORE UPDATE ON interviews
WHEN OLD.status = 'decided'
BEGIN SELECT RAISE(ABORT, 'interview is decided and frozen'); END;

CREATE TRIGGER interviews_no_delete_decided BEFORE DELETE ON interviews
WHEN OLD.status = 'decided'
BEGIN SELECT RAISE(ABORT, 'interview is decided and frozen'); END;

CREATE TRIGGER interviews_pinned BEFORE UPDATE ON interviews
WHEN NEW.template_version IS NOT OLD.template_version OR NEW.applicant_id IS NOT OLD.applicant_id
BEGIN SELECT RAISE(ABORT, 'an interview stays pinned to the version it started on'); END;

CREATE TRIGGER interviews_superseded_final BEFORE UPDATE ON interviews
WHEN OLD.status = 'superseded' AND NEW.status <> 'superseded'
BEGIN SELECT RAISE(ABORT, 'a superseded interview cannot be reopened; start a new one'); END;

-- Answers: only while in progress; must be a real question of the pinned version, with its type.
CREATE TRIGGER answers_open_on_insert BEFORE INSERT ON answers
WHEN (SELECT status FROM interviews WHERE id = NEW.interview_id) IS NOT 'in_progress'
BEGIN SELECT RAISE(ABORT, 'answers can only change while the interview is in progress'); END;

CREATE TRIGGER answers_open_on_update BEFORE UPDATE ON answers
WHEN (SELECT status FROM interviews WHERE id = NEW.interview_id) IS NOT 'in_progress'
BEGIN SELECT RAISE(ABORT, 'answers can only change while the interview is in progress'); END;

CREATE TRIGGER answers_match_template_on_insert BEFORE INSERT ON answers
WHEN NOT EXISTS (
  SELECT 1
    FROM interviews i
    JOIN template_versions tv ON tv.version = i.template_version,
         json_each(tv.content, '$.questions') q
   WHERE i.id = NEW.interview_id
     AND json_extract(q.value, '$.id') = NEW.question_id
     AND json_extract(q.value, '$.type') = NEW.answer_type)
BEGIN SELECT RAISE(ABORT, 'answer must match a question of the pinned version, with the same type'); END;

CREATE TRIGGER answers_match_template_on_update BEFORE UPDATE ON answers
WHEN NOT EXISTS (
  SELECT 1
    FROM interviews i
    JOIN template_versions tv ON tv.version = i.template_version,
         json_each(tv.content, '$.questions') q
   WHERE i.id = NEW.interview_id
     AND json_extract(q.value, '$.id') = NEW.question_id
     AND json_extract(q.value, '$.type') = NEW.answer_type)
BEGIN SELECT RAISE(ABORT, 'answer must match a question of the pinned version, with the same type'); END;

CREATE TRIGGER answers_frozen_on_delete BEFORE DELETE ON answers
WHEN (SELECT status FROM interviews WHERE id = OLD.interview_id) = 'decided'
BEGIN SELECT RAISE(ABORT, 'answers are frozen once the interview is decided'); END;

-- Decisions: interview still open; every disclosure complete; exactly one result per rule
-- of the version; only known results; outcome follows precedence; SKIPPED only after a DECLINE.
CREATE TRIGGER decisions_interview_open BEFORE INSERT ON decisions
WHEN (SELECT status FROM interviews WHERE id = NEW.interview_id) IS NOT 'in_progress'
BEGIN SELECT RAISE(ABORT, 'interview is not in progress'); END;

CREATE TRIGGER decisions_disclosures_complete BEFORE INSERT ON decisions
WHEN EXISTS (
  SELECT 1 FROM json_each(NEW.disclosures) d
   WHERE json_type(d.value, '$.question_id') IS NULL
      OR json_type(d.value, '$.text_shown') IS NULL
      OR json_type(d.value, '$.answer_type') IS NULL
      OR json_type(d.value, '$.value') IS NULL)
BEGIN SELECT RAISE(ABORT, 'every disclosure needs question_id, text_shown, answer_type and value'); END;

CREATE TRIGGER decisions_every_rule BEFORE INSERT ON decisions
WHEN json_array_length(NEW.rule_results) IS NOT
       (SELECT json_array_length(content, '$.rules') FROM template_versions WHERE version = NEW.template_version)
  OR EXISTS (
       SELECT 1
         FROM template_versions tv, json_each(tv.content, '$.rules') r
        WHERE tv.version = NEW.template_version
          AND (SELECT count(*) FROM json_each(NEW.rule_results) x
                WHERE json_extract(x.value, '$.rule_id') = json_extract(r.value, '$.id')) <> 1)
BEGIN SELECT RAISE(ABORT, 'decision must hold exactly one result for every rule of its version'); END;

CREATE TRIGGER decisions_known_results BEFORE INSERT ON decisions
WHEN EXISTS (
  SELECT 1 FROM json_each(NEW.rule_results) x
   WHERE coalesce(json_extract(x.value, '$.result'), '') NOT IN ('PASS', 'DECLINE', 'POSTPONE', 'REFER', 'SKIPPED'))
BEGIN SELECT RAISE(ABORT, 'unknown rule result in decision'); END;

CREATE TRIGGER decisions_outcome_matches BEFORE INSERT ON decisions
WHEN NEW.outcome IS NOT (
  SELECT CASE
           WHEN sum(r = 'DECLINE')  > 0 THEN 'DECLINE'
           WHEN sum(r = 'POSTPONE') > 0 THEN 'POSTPONE'
           WHEN sum(r = 'REFER')    > 0 THEN 'REFER'
           ELSE 'APPROVE'
         END
    FROM (SELECT json_extract(value, '$.result') AS r FROM json_each(NEW.rule_results)))
BEGIN SELECT RAISE(ABORT, 'outcome does not match the rule results'); END;

CREATE TRIGGER decisions_skipped_only_on_decline BEFORE INSERT ON decisions
WHEN NEW.outcome <> 'DECLINE'
 AND EXISTS (SELECT 1 FROM json_each(NEW.rule_results) x WHERE json_extract(x.value, '$.result') = 'SKIPPED')
BEGIN SELECT RAISE(ABORT, 'rules may only be SKIPPED after a knockout DECLINE'); END;

-- Referrals: only for REFER decisions; never deleted; frozen once resolved.
CREATE TRIGGER referrals_only_for_refer BEFORE INSERT ON referrals
WHEN (SELECT outcome FROM decisions WHERE id = NEW.decision_id) IS NOT 'REFER'
BEGIN SELECT RAISE(ABORT, 'only REFER decisions create referrals'); END;

CREATE TRIGGER referrals_no_delete BEFORE DELETE ON referrals
BEGIN SELECT RAISE(ABORT, 'referrals are never deleted'); END;

CREATE TRIGGER referrals_frozen BEFORE UPDATE ON referrals
WHEN OLD.status = 'resolved' OR NEW.decision_id IS NOT OLD.decision_id OR NEW.reasons IS NOT OLD.reasons
BEGIN SELECT RAISE(ABORT, 'referral is frozen once resolved, and its decision and reasons never change'); END;

COMMIT;

-- ===========================================================================
-- How the app uses it (? = parameters; Python sqlite3)
-- ===========================================================================
-- Start (pin the latest published version; the app makes the uuid4):
--   INSERT INTO interviews (id, applicant_id, template_version)
--   SELECT ?, ?, max(version) FROM template_versions WHERE status = 'published';
--
-- Autosave (current value only; the app also deletes follow-ups that no longer apply):
--   INSERT INTO answers (interview_id, question_id, answer_type, value) VALUES (?, ?, ?, ?)
--   ON CONFLICT (interview_id, question_id)
--   DO UPDATE SET answer_type = excluded.answer_type, value = excluded.value,
--                 updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now');
--   UPDATE interviews SET last_activity_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?;
--
-- Submit (one transaction: `with conn:` commits all or rolls back all;
-- a retried submit hits UNIQUE(interview_id), and the app returns the existing decision):
--   INSERT INTO decisions (...) VALUES (...);
--   INSERT INTO referrals (decision_id, reasons) VALUES (?, ?);  -- only if outcome = 'REFER'
--   UPDATE interviews SET status = 'decided', decided_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?;
--
-- Retire a version (urgent rule fix; unsubmitted sessions must restart on the latest):
--   UPDATE template_versions SET status = 'retired', retired_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE version = ?;
--   UPDATE interviews SET status = 'superseded' WHERE template_version = ? AND status = 'in_progress';
--
-- Cleanup (daily; answers go with their interview):
--   DELETE FROM interviews
--    WHERE status <> 'decided'
--      AND last_activity_at < strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-30 days');
