# Discovery: Disclosure Interview

**Why first:** the brief is vague and the system is mission-critical. The interview decides the schema, API and decision engine, so we settle it on paper before the architecture and build each part once.

**Most dangerous failures:** a wrong APPROVE (the worst), a lost answer, a decision saved without every rule run. Also guarded against: a bad template publish, a wrong DECLINE, health-data exposure, duplicate decisions, a decision that can't be explained later.

**Trade-off we chose:** safety and explainability over speed and convenience.

## 1. Interview flow

![Interview flow](diagrams/interview-flow.png)

- **Knockouts:** age outside 18–60, or cancer ≤ 5 years with a known date. A confirm screen catches typos, then the interview ends early and is submitted as usual.
- Everyone else answers Q2–Q7. Follow-ups only add questions, and we only ask what a rule uses.
- **Autosave** on every change (current value only). Changing an answer deletes its follow-ups.
- No outcome is shown before submit.

## 2. Decision flow (at submit)

![Decision flow](diagrams/decision-flow.png)

| Rule | Condition | Result |
|---|---|---|
| R1 Age | Outside 18–60 at submit (inclusive) | DECLINE |
| R2 Cancer | ≤ 5 years since diagnosis / date unknown | DECLINE / REFER |
| R3 Hospital | Now, planned, or last 12 months | POSTPONE |
| R4 Tobacco + heart | Daily tobacco **and** heart condition | REFER |
| R5 Occupation | Hazardous list or "Other" | REFER |
| R6 Free text | Anything beyond empty / no / none / n/a | REFER |
| — | Nothing triggered | APPROVE |

- **Rule doesn't apply → PASS. Rule can't tell → REFER. Rule error → REFER.**
- Age is checked at submit.
- After a knockout, the other rules are recorded as SKIPPED.
- A decision is never saved without every rule's result.
- No AI in decisions.

## 3. Versioning

- **One version holds the questions and the rules.** Once published it's locked. Any change, even wording, makes a new version.
- **Pinned at start.** A session uses the latest version at the moment it starts and finishes on it. Versions are never mixed.
- **Urgent rule fix → retire the old version.** Unsubmitted sessions restart on the latest. Submitted decisions are untouched.
- **Changes go through a PR** with automatic checks before they're published.

## Guarantees

- One server function, `applicable_questions()`, decides what is shown, checked and recorded.
- One version per session.
- Each decision is saved with its disclosures and every rule result, in one go, and never edited.
- The same submit twice gives the same decision.
- Every decision stores its version, so it can be replayed.

## Sessions and roles

- **Session:** pinned to the version it started on. Unsubmitted drafts are deleted after 30 idle days.
- **Roles:**
  - Applicant: views what they submitted
  - Underwriter: referred cases only; adds a decision
  - Support: read-only, every view logged
  - Ops: replays decisions

## Key calls

- A medical "yes" that no rule covers → APPROVE (README literal). See open question 7.
- "Recent" hospital stay = 12 months; "heavy" tobacco = daily
- Declined + concerning free text → no review
- No edits after submit
- A new version applies to interviews **started** after publish

## Open questions

1. Waiting period before re-applying after POSTPONE?
2. Heart-condition and hazardous-occupation lists?
3. Which free-text answers count as "nothing to report"?
4. Does vaping or cannabis count as tobacco? *Assumed: vaping yes, cannabis no.*
5. Review concerning free text even on a decline? *Assumed: no.*
6. How long are decision records kept?
7. Should a medical "yes" that no rule covers still be approved? *Assumed: yes (literal reading).*
8. Does a new version apply from when an interview starts or when it's submitted? *Assumed: when it starts.*
