# Architecture

A small Flask app with one database. Each kind of user has one way into the API, and every decision goes through one submit path. The rules behind it are in [discovery.md](discovery.md).

## Overview

![Architecture overview: the production view, with the key decisions underneath](diagrams/architecture-overview.png)

- Solid shapes are built in this repo. Dashed shapes, and anything marked `*`, are design only.
- The frontend's static files (pages, scripts, images) are served from a CDN at the edge. API responses are never cached there, because they carry health answers.
- How it's run, the targets and the failure cases: [operations.md](operations.md).

## Submit path

![Submit path](diagrams/submit-path.png)

- `applicable_questions()` decides what is shown, checked and recorded.
- `decide()` only works out the answer. It never touches the database, so it's easy to test and replay.
- The recorder only writes. It saves everything or nothing, under the database's write lock, and refuses to save if a rule result is missing. The database refuses it too (see `schema.sql`).

## Where it lives in the code

| Component | Code |
|---|---|
| Every API route, built or stubbed | `app/api.py` |
| Interview service: start, autosave, resume, submit (the recorder), transcript | `app/interviews.py` |
| Decision engine: `applicable_questions()`, `decide()`, answer and template validation | `app/engine.py` |
| Template publishing | `app/templates.py` |
| The template and its golden test applicants | `templates/disclosure.json`, `templates/cases.json` |
| Database connection and transactions | `app/db.py` |
| Schema, loaded by the app as-is | `docs/schema.sql` |

## Key decisions, and the alternatives we rejected

| Decision | Rejected | Why |
|---|---|---|
| One small app and one database | Microservices, queues | A team of four, and submit needs one transaction. Nothing here needs to scale separately. |
| A relational database that enforces the guarantees itself | A document store (MongoDB, DynamoDB) | Submit writes several linked rows that must all save or none. Constraints and triggers are a second line of defence behind the code. |
| Pin each interview to the version it started on | Move answers onto the newest version ("carry-over") | Applicants are held to the wording they saw. Mixing versions makes a decision impossible to explain. |
| Questions and rules versioned together, one number | Separate question and rule versions | Rules point at question ids, so they must change together. One number always means a matching pair. |
| Rules as data, built from a small fixed set of checks | Rules in Python; a general rules engine or expression language; an AI model | Data lets the business change rules through a reviewed, tested PR. A fixed set can be fully validated and explained. A model isn't repeatable or explainable enough for this. |
| Checks answer yes, no or can't tell, and can't tell → REFER | Treat missing information as "no" | Missing information must never become an APPROVE. |
| Decide synchronously inside submit | Decide in a background job | The rules are quick and deterministic, and the applicant gets an answer straight away. A background step can come later if slow checks are added. |
| Template changes through PRs and CI | An authoring UI | Review, history, approvals and tests come for free. The code budget went to the submit path instead. |
| Free text: anything beyond "nothing to report" → a person | Keyword lists or AI classification | A person reads everything written, so nothing is missed. |

## What the API gives each user

Each user can reach only their own routes. Anything else gets a 403. Full spec with examples: [api.md](api.md).

| User | Endpoint | Can do |
|---|---|---|
| Applicant | `/interviews` | Start, answer, resume, submit, see their transcript |
| Business | `/templates` | Publish and retire versions (changes arrive by PR) |
| Underwriter | `/referrals` | See referred cases only and add a decision |
| Support | `/support` | Read-only lookup; every view logged |
| Ops | `/decisions` | Explain and replay any decision |

## Tables

| Table | Holds | Rule |
|---|---|---|
| `template_versions` | Questions and rules JSON, `questions_hash`, `rules_hash`, `status` | Locked once published |
| `interviews` | Applicant, `template_version`, status, `last_activity_at` | The pin |
| `answers` | Current typed answer per question | Autosaved |
| `decisions` | Version, `engine_version`, disclosures, rule results, outcome | Append-only; one per interview |
| `referrals` | Decision, reasons, status, underwriter outcome | Never edits the decision |
| `audit_log` | Who, action, interview, when | Every staff view |
| `users` | Name, role | Applicant, underwriter, support or ops |

## Database

SQLite for the demo, through the starter's `db.connect()` with foreign keys on. `docs/schema.sql` is the file the app loads, so the design and the running schema can't drift. Postgres in production for concurrent writers, permissions and row-level security: `docs/schema.postgres.sql` has the same guarantees, and was tested against PostgreSQL 16 with `docs/check_schema_postgres.py`.

### Locking, on SQLite and on Postgres

- **SQLite (this build):** the database has one write lock. Every save and submit takes it first, so they run one at a time.
- **Postgres (production):** there is no single write lock. Save and submit lock that interview's row first (`SELECT … FOR UPDATE`). Two requests for the same interview wait for each other, and different interviews don't.
- **Both:** one decision per interview is a unique constraint, so even a locking mistake can't save two.

## After the decision

- **APPROVE:** the next system (a quote, or issuing the policy) reads the decision through the API. Nothing is pushed today.
- **REFER:** a referral row is opened in the same transaction. The underwriter's outcome is saved on the referral, never over the decision.
- **Telling the applicant** about a referral outcome is out of scope (open questions 14 and 24).
- **If pushing is needed later:** save a "to send" row in the same transaction as the decision, and let a small worker deliver it. That is the one place a queue belongs.

## Not built

The underwriter workbench and support console UIs. Their API routes exist as stubs in `app/api.py`.

## Diagram sources

Editable sources sit next to the images in `diagrams/`: `.svg` files, and `architecture-overview.excalidraw` and `interview-flow.excalidraw` (open them in Excalidraw).
