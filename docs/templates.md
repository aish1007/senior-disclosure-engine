# Interview templates: authoring and iteration

Two terms, used deliberately:

- **Interview template:** the business's versioned definition of questions, follow-ups and rules.
- **Disclosure interview:** one applicant's run through one published version of a template.

![Template lifecycle](diagrams/template-lifecycle.png)

## What a template is

A template is one JSON file in the repo, `templates/disclosure.json`. Questions, follow-ups and rules live in the same file because rules refer to question ids, so they have to change together.

A complete, valid example (copy from this one):

```json
{
  "questions": [
    {"id": "heart", "type": "yes_no", "text": "Have you ever had a heart condition?"},
    {"id": "tobacco_use", "type": "yes_no", "text": "Do you use tobacco?"},
    {"id": "tobacco_freq", "type": "single_select", "text": "How often?",
     "options": ["occasionally", "weekly", "daily"],
     "show_if": {"q": "tobacco_use", "eq": true}}
  ],
  "rules": [
    {"id": "R4", "code": "DAILY_TOBACCO_WITH_HEART_CONDITION", "outcome": "REFER",
     "reason": "Daily tobacco use together with a heart condition.",
     "when": {"all": [{"q": "heart", "eq": true},
                      {"q": "tobacco_use", "eq": true},
                      {"q": "tobacco_freq", "eq": "daily"}]}}
  ]
}
```

- **Question fields:** `id`, `type`, `text` are required. `options` is for select types only. `show_if` makes it a follow-up and may only point at an earlier question. `required` defaults to true.
- **Rule fields:** `id`, `code` (unique), `outcome` (DECLINE, POSTPONE or REFER), `reason` and `when` are required. `knockout: true` is for DECLINE rules only.
- **Checks** for `when` and `show_if` are listed with examples in [decision-logic.md](decision-logic.md).
- **Editor help:** `templates/disclosure.schema.json` gives autocomplete and hover docs. VS Code picks it up through `.vscode/settings.json`. It's a typing aid only; `make test` is the real check.

Next to it sits `templates/cases.json`: example applicants, each with the outcome and rule results we expect. These are the template's tests.

## Creating and changing a template

1. Product edits the JSON on a branch and opens a pull request. An engineer can pair on it; no special tool is needed.
2. CI runs the checks below and posts an impact report on the PR.
3. Approvals: product and one engineer. Any change to `rules` also needs underwriting, enforced with CODEOWNERS.
4. Merging publishes it.

## Versioning

- Every merge that changes the template creates a new version number, for example v8 → v9.
- **Any change counts, even wording or order.** The applicant is held to the exact text they saw.
- Versions are never edited or deleted, because replay needs them. The database enforces this.
- Each version stores `questions_hash` and `rules_hash`. A wording-only change shows a new questions hash and the same rules hash.

## Testing (CI, blocks the merge)

| Check | What it catches |
|---|---|
| Shape | Missing fields, unknown answer types or rule checks |
| References | A rule or `show_if` that points at a question that doesn't exist or has the wrong type, such as the `tobaco_use` typo |
| Order | A follow-up's `show_if` may only point at an earlier question, so there are no loops, and it must use a value that question can actually have |
| Test applicants | Runs `cases.json` through the real `decide()`. Every case must give the expected outcome and rule results. |
| Impact report | Compares against the live version: which questions and rules changed, and which test applicants' outcomes changed |

The checks are `validate_template()` in `app/engine.py` and `tests/test_template.py`. The impact report is designed, not built.

## Publishing

- On merge, a deploy job calls `POST /templates` with the content and commit SHA. The version is saved and locked. In this build, the app publishes `templates/disclosure.json` on start through the same function, and refuses to start if the template fails validation.
- New disclosure interviews start on it immediately. Nothing else changes.

## Applicants who are mid-interview

- **By default, they finish on the version they started.** A v8 interview stays on v8 after v9 is published, and its decision records v8. Their questions never change under them.
- **Urgent rule fix:** retire v8. Unsubmitted v8 interviews are told to start again on v9. Answers aren't carried over, because the wording may differ. Decisions already made on v8 are untouched, and the business reviews any affected ones by hand.
- **Rollback:** never edit a version. Publish a new one, for example v10 with v8's content, and retire the bad one if needed.
- Drafts idle for 30 days are deleted, so old versions drain away on their own.

## Authoring UI: not built

A pull request with CI already gives review, history, approvals and automatic tests. A UI would mostly rebuild that. The code budget went to the riskier part instead: the submit path (completeness checks, `decide()`, the recorder and the database guards), where a bug means a wrong APPROVE.
