-- Disclosure interview: database schema (PostgreSQL 13+)
--
-- The database itself enforces the guarantees in discovery.md, not just the app:
--   * A published template version never changes. Only published -> retired is allowed.
--   * An interview is pinned to one version for life, and only a published version can be pinned.
--   * Answers must match a question in the pinned version, with the right type, and freeze once decided.
--   * One decision per interview, written once, never updated or deleted.
--   * A decision must hold a result for every rule of its version, and its outcome must match the results.
--   * Audit rows are append-only.

BEGIN;

-- ---------------------------------------------------------------------------
-- Users
-- ---------------------------------------------------------------------------
CREATE TABLE users (
  id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name        TEXT NOT NULL,
  email       TEXT NOT NULL UNIQUE,
  role        TEXT NOT NULL CHECK (role IN ('applicant', 'business', 'underwriter', 'support', 'ops')),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Template versions: questions + rules in one JSON document, one number.
-- content = {"questions": [{"id", "type", "text", "options"?, "show_if"?}, ...],
--            "rules":     [{"id", ...}, ...]}
-- ---------------------------------------------------------------------------
CREATE TABLE template_versions (
  version         INTEGER PRIMARY KEY CHECK (version > 0),
  content         JSONB NOT NULL,
  questions_hash  TEXT NOT NULL CHECK (questions_hash ~ '^[0-9a-f]{64}$'),  -- sha256 of content.questions
  rules_hash      TEXT NOT NULL CHECK (rules_hash ~ '^[0-9a-f]{64}$'),      -- sha256 of content.rules
  source_commit   TEXT NOT NULL,                                            -- git SHA of the merged PR
  status          TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('published', 'retired')),
  published_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  retired_at      TIMESTAMPTZ,
  CHECK (coalesce(jsonb_typeof(content -> 'questions'), '') = 'array'),
  CHECK (coalesce(jsonb_typeof(content -> 'rules'), '') = 'array'),
  CHECK ((status = 'retired') = (retired_at IS NOT NULL))
);

-- ---------------------------------------------------------------------------
-- Interviews: one row per applicant session. template_version is the pin.
-- ---------------------------------------------------------------------------
CREATE TABLE interviews (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  applicant_id      BIGINT NOT NULL REFERENCES users (id),
  template_version  INTEGER NOT NULL REFERENCES template_versions (version),
  status            TEXT NOT NULL DEFAULT 'in_progress'
                    CHECK (status IN ('in_progress', 'decided', 'superseded')),  -- superseded = its version was retired
  started_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_activity_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  decided_at        TIMESTAMPTZ,
  UNIQUE (id, template_version),  -- lets a decision reference (interview, version) as one key
  CHECK ((status = 'decided') = (decided_at IS NOT NULL))
);
CREATE INDEX interviews_applicant_idx ON interviews (applicant_id);
CREATE INDEX interviews_cleanup_idx   ON interviews (last_activity_at) WHERE status <> 'decided';

-- ---------------------------------------------------------------------------
-- Answers: the current value of each answer while the interview is open (autosave = upsert).
-- Typed values in JSON:
--   yes_no true | single_select "daily" | multi_select ["angina"] | date "1994-09-11"
--   partial_date {"year": 2021, "month": 3} or {"unknown": true} | numeric 42 | free_text "..."
-- ---------------------------------------------------------------------------
CREATE TABLE answers (
  interview_id  UUID NOT NULL REFERENCES interviews (id) ON DELETE CASCADE,
  question_id   TEXT NOT NULL,
  answer_type   TEXT NOT NULL CHECK (answer_type IN
                ('yes_no', 'single_select', 'multi_select', 'date', 'partial_date', 'numeric', 'free_text')),
  value         JSONB NOT NULL,
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (interview_id, question_id),
  CHECK (CASE answer_type
           WHEN 'yes_no'        THEN jsonb_typeof(value) = 'boolean'
           WHEN 'single_select' THEN jsonb_typeof(value) = 'string'
           WHEN 'free_text'     THEN jsonb_typeof(value) = 'string'
           WHEN 'multi_select'  THEN jsonb_typeof(value) = 'array'
           WHEN 'numeric'       THEN jsonb_typeof(value) = 'number'
           WHEN 'date'          THEN jsonb_typeof(value) = 'string' AND (value #>> '{}') ~ '^\d{4}-\d{2}-\d{2}$'
           WHEN 'partial_date'  THEN jsonb_typeof(value) = 'object'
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
  id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  interview_id      UUID NOT NULL UNIQUE,  -- one decision per interview, so a retried submit can't create a second
  template_version  INTEGER NOT NULL,
  engine_version    TEXT NOT NULL,         -- git SHA of the decide() code that ran
  as_of             DATE NOT NULL,         -- the date rules were evaluated against (age, "within 5 years")
  disclosures       JSONB NOT NULL,
  rule_results      JSONB NOT NULL,
  outcome           TEXT NOT NULL CHECK (outcome IN ('APPROVE', 'DECLINE', 'POSTPONE', 'REFER')),
  request_id        TEXT NOT NULL,
  decided_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  -- the decision must use the interview's pinned version: versions are never mixed
  FOREIGN KEY (interview_id, template_version) REFERENCES interviews (id, template_version),
  CHECK (jsonb_typeof(disclosures) = 'array' AND jsonb_array_length(disclosures) > 0),
  CHECK (NOT jsonb_path_exists(disclosures,
         '$[*] ? (!(exists(@.question_id) && exists(@.text_shown) && exists(@.answer_type) && exists(@.value)))')),
  CHECK (jsonb_typeof(rule_results) = 'array')
);

-- ---------------------------------------------------------------------------
-- Referrals: the underwriter queue. The underwriter's outcome lives here,
-- so the system decision is never edited.
-- ---------------------------------------------------------------------------
CREATE TABLE referrals (
  id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  decision_id    BIGINT NOT NULL UNIQUE REFERENCES decisions (id),
  reasons        JSONB NOT NULL CHECK (jsonb_typeof(reasons) = 'array'),  -- rule ids that said REFER
  status         TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'claimed', 'resolved')),
  assigned_to    BIGINT REFERENCES users (id),
  final_outcome  TEXT CHECK (final_outcome IN ('APPROVE', 'DECLINE', 'POSTPONE')),
  notes          TEXT,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  resolved_at    TIMESTAMPTZ,
  CHECK (status = 'open' OR assigned_to IS NOT NULL),
  CHECK ((status = 'resolved') = (final_outcome IS NOT NULL AND resolved_at IS NOT NULL))
);
CREATE INDEX referrals_queue_idx ON referrals (status, created_at);

-- ---------------------------------------------------------------------------
-- Audit log: who looked at or did what. Append-only.
-- ---------------------------------------------------------------------------
CREATE TABLE audit_log (
  id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at            TIMESTAMPTZ NOT NULL DEFAULT now(),
  actor_id      BIGINT NOT NULL REFERENCES users (id),
  action        TEXT NOT NULL,  -- view_transcript, view_referral, resolve_referral, replay, publish, retire
  interview_id  UUID,           -- no FK: the log outlives deleted drafts
  request_id    TEXT NOT NULL,
  details       JSONB
);
CREATE INDEX audit_log_interview_idx ON audit_log (interview_id);

-- ===========================================================================
-- Guards
-- ===========================================================================

-- Decisions and audit rows: no UPDATE, no DELETE, ever.
CREATE FUNCTION forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% rows are append-only', TG_TABLE_NAME;
END $$;

CREATE TRIGGER decisions_append_only BEFORE UPDATE OR DELETE ON decisions
  FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER audit_log_append_only BEFORE UPDATE OR DELETE ON audit_log
  FOR EACH ROW EXECUTE FUNCTION forbid_change();

-- Template versions: locked once published; only published -> retired; never deleted.
CREATE FUNCTION template_versions_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'template versions are never deleted (replay needs them)';
  END IF;
  IF (NEW.version, NEW.content, NEW.questions_hash, NEW.rules_hash, NEW.source_commit, NEW.published_at)
     IS DISTINCT FROM
     (OLD.version, OLD.content, OLD.questions_hash, OLD.rules_hash, OLD.source_commit, OLD.published_at)
     OR NOT (OLD.status = 'published' AND NEW.status = 'retired') THEN
    RAISE EXCEPTION 'template version % is locked; only published -> retired is allowed', OLD.version;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER template_versions_locked BEFORE UPDATE OR DELETE ON template_versions
  FOR EACH ROW EXECUTE FUNCTION template_versions_guard();

-- Interviews: start only on a published version; the pin never changes; decided means frozen.
CREATE FUNCTION interviews_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF (SELECT status FROM template_versions WHERE version = NEW.template_version) <> 'published' THEN
      RAISE EXCEPTION 'cannot start an interview on retired version %', NEW.template_version;
    END IF;
    RETURN NEW;
  END IF;
  IF OLD.status = 'decided' THEN
    RAISE EXCEPTION 'interview % is decided and frozen', OLD.id;
  END IF;
  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;
  IF NEW.template_version <> OLD.template_version OR NEW.applicant_id <> OLD.applicant_id THEN
    RAISE EXCEPTION 'interview % stays pinned to version %', OLD.id, OLD.template_version;
  END IF;
  IF OLD.status = 'superseded' AND NEW.status <> 'superseded' THEN
    RAISE EXCEPTION 'a superseded interview cannot be reopened; start a new one';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER interviews_pinned BEFORE INSERT OR UPDATE OR DELETE ON interviews
  FOR EACH ROW EXECUTE FUNCTION interviews_guard();

-- Answers: only while in progress; must be a real question of the pinned version, with its type.
CREATE FUNCTION answers_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
  iv  interviews%ROWTYPE;
  q   jsonb;
BEGIN
  IF TG_OP = 'DELETE' THEN
    SELECT * INTO iv FROM interviews WHERE id = OLD.interview_id;
    IF FOUND AND iv.status = 'decided' THEN
      RAISE EXCEPTION 'answers are frozen once the interview is decided';
    END IF;
    RETURN OLD;
  END IF;

  SELECT * INTO iv FROM interviews WHERE id = NEW.interview_id;
  IF iv.status <> 'in_progress' THEN
    RAISE EXCEPTION 'answers can only change while the interview is in progress';
  END IF;

  SELECT el INTO q
    FROM template_versions tv, jsonb_array_elements(tv.content -> 'questions') el
   WHERE tv.version = iv.template_version AND el ->> 'id' = NEW.question_id;
  IF q IS NULL THEN
    RAISE EXCEPTION 'question % is not in template version %', NEW.question_id, iv.template_version;
  END IF;
  IF q ->> 'type' <> NEW.answer_type THEN
    RAISE EXCEPTION 'question % expects type %, got %', NEW.question_id, q ->> 'type', NEW.answer_type;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER answers_checked BEFORE INSERT OR UPDATE OR DELETE ON answers
  FOR EACH ROW EXECUTE FUNCTION answers_guard();

-- Decisions: interview still open; exactly one result per rule of the version;
-- outcome follows precedence; SKIPPED only after a knockout DECLINE.
CREATE FUNCTION decisions_check() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
  rules     jsonb;
  expected  text;
BEGIN
  IF (SELECT status FROM interviews WHERE id = NEW.interview_id) IS DISTINCT FROM 'in_progress' THEN
    RAISE EXCEPTION 'interview % is not in progress', NEW.interview_id;
  END IF;

  SELECT content -> 'rules' INTO rules FROM template_versions WHERE version = NEW.template_version;

  IF jsonb_array_length(NEW.rule_results) <> jsonb_array_length(rules)
     OR EXISTS (SELECT 1 FROM jsonb_array_elements(rules) r
                 WHERE (SELECT count(*) FROM jsonb_array_elements(NEW.rule_results) x
                         WHERE x ->> 'rule_id' = r ->> 'id') <> 1) THEN
    RAISE EXCEPTION 'decision must hold exactly one result for every rule of version %', NEW.template_version;
  END IF;

  IF EXISTS (SELECT 1 FROM jsonb_array_elements(NEW.rule_results) x
              WHERE coalesce(x ->> 'result', '') NOT IN ('PASS', 'DECLINE', 'POSTPONE', 'REFER', 'SKIPPED')) THEN
    RAISE EXCEPTION 'unknown rule result in decision';
  END IF;

  SELECT CASE
           WHEN bool_or(x ->> 'result' = 'DECLINE')  THEN 'DECLINE'
           WHEN bool_or(x ->> 'result' = 'POSTPONE') THEN 'POSTPONE'
           WHEN bool_or(x ->> 'result' = 'REFER')    THEN 'REFER'
           ELSE 'APPROVE'
         END
    INTO expected
    FROM jsonb_array_elements(NEW.rule_results) x;

  IF NEW.outcome <> expected THEN
    RAISE EXCEPTION 'outcome % does not match the rule results (expected %)', NEW.outcome, expected;
  END IF;

  IF expected <> 'DECLINE' AND NEW.rule_results @> '[{"result": "SKIPPED"}]' THEN
    RAISE EXCEPTION 'rules may only be SKIPPED after a knockout DECLINE';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER decisions_complete BEFORE INSERT ON decisions
  FOR EACH ROW EXECUTE FUNCTION decisions_check();

-- Referrals: only for REFER decisions; never deleted; frozen once resolved.
CREATE FUNCTION referrals_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF (SELECT outcome FROM decisions WHERE id = NEW.decision_id) IS DISTINCT FROM 'REFER' THEN
      RAISE EXCEPTION 'only REFER decisions create referrals';
    END IF;
    RETURN NEW;
  END IF;
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'referrals are never deleted';
  END IF;
  IF OLD.status = 'resolved' OR NEW.decision_id <> OLD.decision_id OR NEW.reasons <> OLD.reasons THEN
    RAISE EXCEPTION 'referral % is frozen (resolved, or its decision and reasons changed)', OLD.id;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER referrals_checked BEFORE INSERT OR UPDATE OR DELETE ON referrals
  FOR EACH ROW EXECUTE FUNCTION referrals_guard();

COMMIT;

-- ===========================================================================
-- How the app uses it ($n = parameters)
-- ===========================================================================
-- Start (pin the latest published version):
--   INSERT INTO interviews (applicant_id, template_version)
--   SELECT $1, max(version) FROM template_versions WHERE status = 'published'
--   RETURNING id, template_version;
--
-- Autosave (current value only; the app also deletes follow-ups that no longer apply):
--   INSERT INTO answers (interview_id, question_id, answer_type, value) VALUES ($1, $2, $3, $4)
--   ON CONFLICT (interview_id, question_id)
--   DO UPDATE SET answer_type = EXCLUDED.answer_type, value = EXCLUDED.value, updated_at = now();
--   UPDATE interviews SET last_activity_at = now() WHERE id = $1;
--
-- Submit (one transaction; a retried submit hits UNIQUE(interview_id), and the app returns the existing decision):
--   BEGIN;
--   INSERT INTO decisions (...) VALUES (...) RETURNING id;
--   INSERT INTO referrals (decision_id, reasons) VALUES ($id, $reasons);  -- only if outcome = 'REFER'
--   UPDATE interviews SET status = 'decided', decided_at = now() WHERE id = $1;
--   COMMIT;
--
-- Retire a version (urgent rule fix; unsubmitted sessions must restart on the latest):
--   BEGIN;
--   UPDATE template_versions SET status = 'retired', retired_at = now() WHERE version = $1;
--   UPDATE interviews SET status = 'superseded' WHERE template_version = $1 AND status = 'in_progress';
--   COMMIT;
--
-- Cleanup (daily; answers go with their interview):
--   DELETE FROM interviews WHERE status <> 'decided' AND last_activity_at < now() - interval '30 days';
