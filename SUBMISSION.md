# Submission

## Time spent

About 6 hours in total.

## Summary

I designed the disclosure engine and built the applicant's path through it: start, autosave, resume, submit and transcript.

The central idea is **one submit path that can't approve by accident**:

- Questions and rules are versioned data, and each interview is pinned to the version it started on.
- A pure `decide()` runs every rule with three-valued logic (yes, no, can't tell). "Can't tell" and errors become REFER, never APPROVE.
- The result is frozen together with exactly what the applicant was shown, in one transaction. The database refuses anything incomplete.

The design is in `docs/`. Start with `docs/README.md`, then `discovery.md`.

## Assumptions

All 27 are in `docs/open-questions.md`. These are the ones that change outcomes:

- **Age:** age is measured on the submission date (Pacific time), and 18 and 60 are both allowed.
- **Cancer:** "within 5 years" means diagnosed on or after the same day 5 years ago.
- **Knockouts:** age and cancer within 5 years end the interview early.
- **Hospital:** "recent" means the last 12 months. In hospital now, surgery planned, or a stay in the last 12 months means POSTPONE.
- **Tobacco:** "heavy" means daily. Vaping counts as tobacco; cannabis doesn't.
- **Occupation:** the hazardous list is work at heights, heavy machinery, explosives, and offshore or mining. "Other" means REFER.
- **Free text:** anything other than blank, "no", "none" or "n/a" goes to a person (REFER). I don't use keyword lists or AI.
- **Unclear answers:** "don't know" and a year-only date that straddles the 5-year line can't be decided, so they become REFER.
- **Medical "yes" with no rule:** a heart condition without daily tobacco, for example, is approved, because I follow the brief literally. This is flagged as the top question for the business, because it's a wrong-APPROVE risk.
- **New versions:** a new template version applies to interviews started after it's published. A decline is final, with no human review of free text.

## What you are standing behind

**Production-ready: the applicant path, with submit at its core.**

| What | Where |
|---|---|
| Endpoints (all under `/api/v1`) | `POST /interviews`, `GET /interviews/{id}`, `PUT /interviews/{id}/answers/{question_id}`, `POST /interviews/{id}/submit`, `GET /interviews/{id}/transcript` |
| Interview service and recorder | `app/interviews.py` |
| Decision engine (pure: no database, no clock) | `app/engine.py` |
| Transactions | `app/db.py` |
| Invariants enforced by the database | `docs/schema.sql`, which the app loads as-is |
| Template and golden test applicants | `templates/disclosure.json`, `templates/cases.json` |

I picked this slice because a defect here becomes a wrong decision or a lost answer: real money, legal exposure and harm to the applicant. A bug anywhere else is an inconvenience.

**What "production-ready" means for this slice:**

- **Fails closed.** Missing information, "don't know" or a rule error gives REFER. APPROVE only happens when every rule explicitly passes.
- **Complete.** The server works out which questions applied from the stored answers, never from the client. Submit refuses while any required question that applies is unanswered. Every rule runs and gets a recorded result (PASS, an outcome, REFER or SKIPPED). Two independent checks refuse to save a decision missing a rule: one in Python and one in a database trigger.
- **Faithful record.** The decision stores the exact wording and options shown, every answer, every rule result, the template and engine versions and the date used. The transcript is read from that frozen record, never from the current template.
- **Atomic and safe to repeat.** The decision, any referral and the "decided" status save together or not at all, under the write lock. Submitting again returns the same decision, with no second record.
- **Safe with concurrency.** Two tabs saving or submitting at once are serialised. A stale follow-up answer is deleted when its parent changes, and can never reach a decision.
- **Defence in depth.** Database triggers lock published versions and the pin, keep decisions and the audit log append-only, freeze answers after submit, and check that outcomes match the rule results.
- **Operable.** JSON errors with codes a frontend can act on, a request id on every response, and no health data in the logs.
- **Tested.** 196 tests at 99% line coverage: rule boundaries (17, 18, 60, 61, 29 February, year-only dates), the 19 golden applicants, double and concurrent submit, an oversized body and a busy database. Every database invariant was also attacked directly: 39 break-it checks passed on both SQLite and PostgreSQL 16.

**Scaffolding and stubs:**

- Every staff route in `app/api.py` (referrals, support, explain and replay, template admin) returns 501. Each already has its role check and a one-line plan.
- `app/auth.py`: a placeholder `X-User-Id` header with 5 demo users (1 applicant, 2 underwriter, 3 support, 4 ops, 5 business).
- Templates are published from `templates/disclosure.json` when the app starts.
- `templates/disclosure.schema.json` is editor help only, for autocomplete in VS Code.

**Design only:**

- Underwriter workbench and support console. The API is specified in `docs/api.md`.
- Explain and replay, and the publish and retire API with an impact report (`docs/templates.md`).
- CODEOWNERS for rule changes, a CI pipeline, encryption at rest, a retention policy and the idle-interview cleanup job (`docs/operations.md`).
- Postgres in production: the schema is written and tested, but the app runs on SQLite.
- The production view: edge protection, load balancer, second API instance, standby, backups, sign-in provider and monitoring (`docs/operations.md`).

## What I cut or deferred, and why

- **An authoring UI.** Pull requests with CI already give review, history, approvals and tests. The code budget went to the submit path, where a bug means a wrong APPROVE.
- **Carrying answers over to a new version.** Applicants are held to the wording they saw. Mixing versions makes a decision impossible to explain. When a version is retired, unsubmitted interviews start again.
- **AI or keyword matching for free text.** Neither is repeatable or explainable enough to decide on. A person reads anything written.
- **Staff routes, real sign-in, encryption, a CI pipeline.** Each matters, but none changes whether an applicant's decision is correct. All are in `docs/rollout.md`.
- **Next, in order:**
  1. Real sign-in, plus a "my interviews" endpoint so applicants can resume on another device.
  2. The underwriter referral queue. REFER cases currently have nowhere to go.
  3. CI, CODEOWNERS and the impact report for template changes, plus a test that fails when any rule has no golden case.
  4. Explain and replay.
  5. Encryption and retention, then Postgres.

## Risks you would want the team to know about

1. **A valid but wrong rule change.** Changing the age limit from 60 to 65 passes the validator, because the validator checks shape, not meaning. Only the golden cases and a reviewer catch it, and `cases.json` can be edited in the same pull request. CODEOWNERS for underwriting isn't set up yet.
2. **A medical "yes" that no rule covers is approved.** This follows the brief literally and is open question 3.
3. **Sign-in is a placeholder.** Anyone who can reach the API can claim any user id. It must not be exposed before real authentication exists.
4. **Health data isn't encrypted,** and deletion requests conflict with append-only decision records. Both need a policy.
5. **Replay depends on old engine code.** The engine version is recorded on every decision, but nothing yet keeps old versions of the code runnable.
6. **REFER volume.** Sending "can't tell" to a person is safe, but it could overload underwriting. Measure it in the pilot.
7. **No CI pipeline file yet.** The checks only run when someone runs `make test`.

## How I used AI

**Tools:** Claude (claude.ai), partly by voice, and Claude Code for the final git setup and these written video answers. **[Fill in: any other tool you used.]**

- **Chat 1, discovery:** worked through the brief, gray areas, edge cases and the interview plan, ending in `docs/discovery.md`.
- **Chat 2, everything else:** an architecture review, then the design docs, the schema, the code and the tests. After that I went through every function line by line, with visual walk-throughs, until I could explain each one.
- **Claude Code, wrap-up:** planning and making the commits, pushing the repository, and writing the answers to the video questions below.

**Key prompts, in order (more in `PROMPT_LOG.md`).** Quoted as I typed them, typos included. "…" marks a cut.

| Prompt | What it changed |
|---|---|
| Chat 1: "business rule did not mention anything about users with just heart condition, so I believe its a gray area" | Flagged as a gray area. I chose to follow the brief literally and made it the top open question. |
| Chat 1: "What about the followup question un-answered? For eg: Tobacco use, and how often. Whats the end result?" | A blank required answer blocks submit. "Don't know" becomes REFER only when a rule needs that answer. |
| Chat 1: "So, my suggestion would be to draw out all possible flow charts of participants interview with rules run." | Testing each rule's own branches, plus random-input tests, instead of every combination. |
| Chat 1: "so I dont think the superseding thing is necessary. … So why we need to catch the user edits?" | No answer history: each answer is autosaved as its current value, and the record is frozen at submit. |
| Chat 1: "so my suggestion is those who are declined, should be skipped with rest of the questions. But those who are referrred and postponed, should have full disclosure." | Knockouts: an out-of-range age or a recent cancer diagnosis ends the interview early. |
| "Do you think this is teh right architecure? are these qns answered here?" (with my flowchart and the four video questions) | Found the silent wrong APPROVE as the main risk. "Can't tell" became REFER. |
| "why carry_over is not needed?" | Carry-over was removed. Each interview stays on the version it started on. |
| "add two diagrams, remember to add stubs in coding slice when we implement it later" | Every route outside the slice is stubbed with its role check and `# TODO: implement`. |
| "also answer me, are we making a call to backend for each question? wouldnt that overwhelm the backend?" | Kept one call per answer. The load numbers are in `docs/operations.md`. |
| "Is the data model sound? Does the API make sense for a frontend? Can the business change interviews safely? Answer plainly, dont do code change" | A review against the grading criteria before I accepted the design. |
| "how does a new developer know how to write on and edit this template?" | Exposed the invalid example in `docs/templates.md`. Fixed, with an editor schema and two tests. |
| "Go step by step. Only if I understand the first step, I should go to the next step" | The function-by-function walk through `app/interviews.py` and `app/engine.py`. |
| "Why this architechture? can you defend>? this looks very simpole, where are the failure cases? No where it's not considered." | The production view: a failure table, retries, replication and attack protection in `docs/operations.md`. |
| "Not happy with the diagram it's not something i would understand immediately. Keep it simple Don't have things uniform" | The architecture diagram was redrawn as one simple flow. |
| "Need two diagrams, one is architechute production view, also include small diagram below it for key decision we made made, with the alternatives i rejected." | The key decisions and the rejected alternatives are on the diagram and in `docs/architecture.md`. |
| "Also, need openapi file, for clearly documented api request and response" | `docs/openapi.yaml`, checked against all 19 routes. |
| "i have already done some work on it on the md files, review it critically and say what's needed and what's not and add necessary" | Fixed places where the docs disagreed with the code, and rewrote operations, rollout and open questions. |

**How I checked the output:**

- I ran the tests (196, 99% coverage), including on a clean checkout with `make setup && make test`.
- I ran every invariant attack against SQLite and PostgreSQL 16.
- I tested every happy path by hand with curl and with an interactive script.
- I questioned each design decision until I could defend it, and I read the code function by function.

**What the AI got wrong, or I rejected:**

- **It wrote to `PROMPT_LOG.md` and `SUBMISSION.md` without being asked.** I had both reverted.
- **The first discovery doc was too long and invited questions.** I had it cut down to the decisions only.
- **The template example in `docs/templates.md` was invalid:** it was missing `code` and `reason`, so anyone copying it would fail validation. I found this while asking how a new developer would edit a template. It's fixed, and a test now keeps the example valid.
- **The API spec documented an `Idempotency-Key` header the code didn't implement.** I aligned the docs with the real behaviour, where submitting again returns the same decision.
- **The tests caught two bugs in generated code.** ISO week dates like `2026-W50-5` were accepted as valid dates; that's fixed with a strict format. A broken knockout condition could crash the question list; now it counts as "not true", and the rule goes to REFER on submit.
- **One diagram rendered 6,000 pixels wide and couldn't be read.** It was redrawn.

**Is `PROMPT_LOG.md` complete?** No, on purpose. It's a selection of 28 prompts that shaped the design and the code, in order and grouped by stage, with my wording kept and long pastes cut. Left out: short follow-ups like "yes" or "?", repeated questions while I learned the code, clarifying questions whose answers didn't change the design, and small talk. I used a chat UI, which doesn't read `AGENTS.md`, so I copied them from the chat history afterwards. From entry 29 on, the prompts are from Claude Code, which read `AGENTS.md` and logged every message as I sent it, with nothing left out.

## Video

**I wasn't able to record the video.** In its place, here are written answers to the architecture walkthrough and the four questions from the brief. I'm happy to walk through any of it live.

### Architecture walkthrough

- One Flask service and one relational database. It runs on SQLite here; the PostgreSQL schema is written and tested.
- Questions and rules are versioned data in `templates/disclosure.json`. Each interview is pinned to the version it started on, so a new version never changes an interview already in progress.
- The applicant path is: start, save one answer per call, submit, then read the transcript.
- On submit, a pure `decide()` in `app/engine.py` runs every rule; it uses no database and no clock. The decision, any referral and the "decided" status are then saved in one transaction.
- Database triggers are a second line of defence. They lock published versions, keep decisions append-only and freeze answers after submit.

### 1. How does the decision record capture every disclosure that applied?

- The server works out which questions applied, using `applicable_questions()` on the stored answers and the pinned template version. It never takes this from the client.
- On submit, the decision record freezes the exact wording and options the applicant saw, every answer, every rule result, the template and engine versions, and the date used.
- If a parent answer changes, its old follow-up answers are deleted. So a stale disclosure can never reach the decision.
- The transcript is read from that frozen record, never from the current template. It always shows exactly what this applicant saw and said.

### 2. How do you make sure every required question was answered and every rule was run?

- Submit is refused while any required question that applies is still unanswered. The server re-checks this from the stored answers.
- `decide()` runs every rule, and one rule firing never stops the others. Each rule gets a recorded result: PASS, its outcome, REFER or SKIPPED.
- SKIPPED only appears after a knockout (age, or cancer within 5 years), when that rule's questions were never asked. The reason is saved with it.
- Two independent checks refuse to save a decision with a missing rule result: one in Python and one in a database trigger.
- This is proven by 19 golden test applicants, boundary tests (ages 17/18/60/61, 29 February, year-only dates) and random-input tests.

### 3. What is the most dangerous failure, and how does the design deal with it?

- The most dangerous failure is a silent wrong APPROVE: someone is insured who should have been declined, postponed or referred. That means real money, legal exposure and harm to the applicant.
- The design fails closed. Rules use three values (yes, no, can't tell), and "don't know", missing data or a rule error all become REFER, never APPROVE.
- APPROVE happens only when every rule explicitly passes. The order of precedence is DECLINE, then POSTPONE, then REFER, then APPROVE.
- A second route to a wrong APPROVE is a rule change that is valid but wrong, such as raising the age limit from 60 to 65. The golden test cases and code review guard against it, and underwriting sign-off (CODEOWNERS) is next.
- One known gap is flagged openly: a medical "yes" that no rule covers is approved, because I followed the brief literally. It's the top open question for the business.

### 4. What did you cut, and what would you build next?

- **Cut:**
  - an authoring UI, since pull requests and CI already give review and history
  - carrying answers over to a new version
  - AI or keyword matching for free text; a person reads anything written
  - real sign-in, encryption and a CI pipeline
- Staff routes (referrals, support, explain, template admin) return 501. Each already has its role check.
- **Next, in order:**
  1. Real sign-in, plus "my interviews" so applicants can resume on another device.
  2. The underwriter referral queue, because REFER cases have nowhere to go yet.
  3. CI, CODEOWNERS and an impact report for template changes.
  4. Explain and replay.
  5. Encryption and retention, then move to PostgreSQL.

## Anything else

- `make all` starts the API on `http://localhost:5000`, and `make test` runs the 196 tests.
- Try it with a header like `X-User-Id: 1`. The full flow with example requests is in `docs/api.md` and `docs/openapi.yaml`.
