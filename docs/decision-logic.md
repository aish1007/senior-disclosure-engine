# Decision logic

## How rules are represented

Rules are data in the template, next to the questions. Each rule has an id, the outcome it gives when it fires, and a condition built from a small, fixed set of checks:

| Check | Example |
|---|---|
| `eq` | `{"q": "heart", "eq": true}` |
| `any_of` | `{"q": "occupation", "any_of": ["work at heights", "explosives", "other"]}` (for multi-select: any chosen value in the list) |
| `age_between` | `{"q": "dob", "age_between": [18, 60]}` |
| `within_years` | `{"q": "cancer_date", "within_years": 5}` |
| `text_beyond` | `{"q": "anything_else", "text_beyond": ["", "no", "none", "n/a"]}` |
| `all` / `any` / `not` | Combine checks |

The six rules live in [`templates/disclosure.json`](../templates/disclosure.json). Each rule has an id, a reason code, the outcome when it fires, a plain reason, its condition (`when`), and whether it's a knockout:

```json
{"id": "R4", "code": "DAILY_TOBACCO_WITH_HEART_CONDITION", "outcome": "REFER",
 "reason": "Daily tobacco use together with a heart condition.",
 "when": {"all": [{"q": "heart", "eq": true}, {"q": "tobacco_use", "eq": true}, {"q": "tobacco_freq", "eq": "daily"}]}}
```

| Rule | Code | Fires when | Outcome |
|---|---|---|---|
| R1 | `AGE_OUT_OF_RANGE` | Age on the submit date is outside 18–60 (both ends allowed). Knockout. | DECLINE |
| R2 | `CANCER_WITHIN_5_YEARS` | Cancer, diagnosed on or after the same day 5 years ago. Knockout. | DECLINE |
| R3 | `HOSPITAL_NOW_PLANNED_OR_RECENT` | In hospital now, surgery planned, or in hospital in the last 12 months | POSTPONE |
| R4 | `DAILY_TOBACCO_WITH_HEART_CONDITION` | Heart condition, uses tobacco, and uses it daily | REFER |
| R5 | `HAZARDOUS_OCCUPATION` | Work at heights, heavy machinery, explosives, offshore or mining, or "other" | REFER |
| R6 | `FREE_TEXT_NEEDS_REVIEW` | Anything written in "anything else" beyond nothing to report | REFER |

**Why R4 also checks `tobacco_use`:** without it, a non-smoker with a heart condition would never be asked how often they smoke, and R4 would say "can't tell" and refer them. Checking `tobacco_use` first makes it a clear PASS. A golden test applicant guards this.

**Why a fixed set of checks instead of free expressions:** CI can verify every reference and type, the business can't write something the engine can't evaluate, and every result is easy to explain.

## How rules are evaluated

`decide(content, answers, as_of)` is a pure function. `content` is one template version: its questions and its rules. It doesn't touch the database or read the clock, because `as_of` is passed in. That's what makes it easy to test and replay.

- Every check answers **yes**, **no** or **can't tell**.
- A rule that's **yes** gives its outcome. **No** gives PASS. **Can't tell** gives REFER.
- `all` is "no" as soon as one part is "no", so a heart condition of "no" makes R4 PASS even though tobacco frequency was never asked. It's only "can't tell" when nothing settles it.
- **Every rule gets a recorded result.** One rule firing never stops the others. After a knockout, a rule whose questions were never asked is recorded as SKIPPED, with the reason.
- **The date:** `as_of` is Acme's local date (Pacific time) when the applicant submits. It's saved on the decision, and replay uses the saved date.

How the combiners treat "can't tell":

| Combiner | Yes when | No when | Otherwise |
|---|---|---|---|
| `all` | every part is yes | any part is no | can't tell |
| `any` | any part is yes | every part is no | can't tell |
| `not` | the part is no | the part is yes | can't tell |

## Conflicts between rules

Several rules can fire at once. The strictest outcome wins:

**DECLINE > POSTPONE > REFER > APPROVE.** APPROVE only happens when every rule is PASS.

- **DECLINE first:** postponing or referring someone who will be declined anyway wastes their time.
- **POSTPONE before REFER:** an underwriter can't assess someone who is in hospital now.
- **REFER before APPROVE:** when unsure, a human looks.

Every rule that fired is saved and shown to underwriters and ops, not just the winner.

**Reason codes.** Every rule result is saved with its code. A decision's reason codes are the codes of every rule whose result is DECLINE, POSTPONE or REFER. PASS and SKIPPED add none. A suffix shows when the rule couldn't be checked: `CANCER_WITHIN_5_YEARS_UNKNOWN` for "don't know", or `..._ERROR` when the rule itself failed.

*Example:* someone in hospital now (R3 POSTPONE) who also smokes daily and has a heart condition (R4 REFER) gets **POSTPONE**, and both reasons are saved.

## Five applicants, end to end

Run through the real engine, with the submit date as 2026-12-11.

| Applicant | R1 | R2 | R3 | R4 | R5 | R6 | Outcome | Reason codes |
|---|---|---|---|---|---|---|---|---|
| Healthy, office job | PASS | PASS | PASS | PASS | PASS | PASS | APPROVE | none |
| Heart condition, daily tobacco | PASS | PASS | PASS | REFER | PASS | PASS | REFER | `DAILY_TOBACCO_WITH_HEART_CONDITION` |
| Cancer, date "don't know" | PASS | REFER | PASS | PASS | PASS | PASS | REFER | `CANCER_WITHIN_5_YEARS_UNKNOWN` |
| In hospital now, heart condition, daily tobacco | PASS | PASS | POSTPONE | REFER | PASS | PASS | POSTPONE | `HOSPITAL_NOW_PLANNED_OR_RECENT`, `DAILY_TOBACCO_WITH_HEART_CONDITION` |
| Age 16 | DECLINE | SKIPPED | SKIPPED | SKIPPED | SKIPPED | SKIPPED | DECLINE | `AGE_OUT_OF_RANGE` |

## Missing or ambiguous information

| Situation | What happens |
|---|---|
| A required question is unanswered | Submit is refused with the list of missing questions. No decision is made. |
| "Don't know", for example the cancer date | Can't tell → REFER |
| A partial date: a year only, or a year and month | If every day it could mean gives the same answer, use it. Otherwise REFER. *Cancer in 2021, submitted Dec 11, 2026: Jan 1, 2021 is more than 5 years ago but Dec 31, 2021 isn't, so REFER.* |
| The "anything else" answer | Anything beyond empty, "no", "none" or "n/a" → REFER. No AI. The other free-text answers, like the name, feed no rule. |
| "Anything else" left blank | It's optional, so blank means nothing to report: PASS. |
| A follow-up never asked because its parent answer made it irrelevant | Treated as not disclosed. `all` / `any` handle it, so a heart condition of "no" makes R4 PASS. |
| Knockout (age, or cancer within 5 years with a known date) | The interview ends early. R1 or R2 says DECLINE, and rules whose questions were never asked are saved as SKIPPED. |
| A rule errors, or uses a check the engine doesn't know | REFER, with an `_ERROR` reason code. Never APPROVE. |
| Age | Whole years on the submit date (`as_of`). 18 and 60 are both allowed. |
| A medical "yes" that no rule covers, for example a heart condition without daily tobacco | APPROVE, following the brief literally. This is the biggest open question (number 3). |

## What the rule language can't do yet

- No check for numeric answers. A numeric question can be asked, but no rule can test it.
- No arithmetic across questions, for example height and weight together.
- No comparing two dates with each other.
- No rule that depends on another rule's result.
- Adding a check needs an engineer: one function, the template validator, the editor schema and tests. That's on purpose, so the business can't publish something the engine can't explain.

## Safety net

- The database refuses a decision that's missing a rule result, or whose outcome doesn't match its results (see `schema.sql`).
- Tests cover:
  - every rule, with answers that fire it and answers that don't
  - "can't tell" on each combiner, and through the cancer date, the only answer in this template that can be unknown
  - a rule that can't run: REFER, never APPROVE
  - precedence: POSTPONE over REFER directly, and the strictest-wins rule on 4,000 random applicants
  - the 19 golden test applicants
  - on those random applicants, "can't tell" or an error never leads to APPROVE, and SKIPPED only appears with a DECLINE
