# Frontend API

Base path `/api/v1`. JSON in and out. Ids are shortened in the examples.

The same API as a machine-readable file, with every request, response and error: [openapi.yaml](openapi.yaml) (OpenAPI 3.1).

**Built or designed.** The applicant routes are built and tested. The underwriter, support, ops and business routes are designed: each checks the caller's role, then returns 501. The OpenAPI file marks every route.

## The flow at a glance

An applicant goes from start to decision like this. The right-hand column says what the web app does with each response:

![Applicant flow from start to decision, with what the web app does with each response](diagrams/api-sequence.png)

Which routes each kind of user can reach is in "Who can call what" at the end.

## Every request

- **Who's calling.** In production: `Authorization: Bearer <token>` from the identity provider, carrying the user id and role. In this build: an `X-User-Id` header, with demo users 1 (applicant), 2 (underwriter), 3 (support), 4 (ops) and 5 (CI). Each route checks the role, and anything else gets a 403. Applicants can only reach their own interviews.
- `X-Request-Id`: echoed back and logged. Generated if missing.
- Staff reads (underwriter, support, ops) are written to `audit_log`.

## Errors

```json
{"error": {"code": "missing_answers", "message": "Some questions still need an answer.",
           "details": {"missing": ["occupation"]}},
 "request_id": "req-123"}
```

| Status | When |
|---|---|
| 400 | Malformed request |
| 401 / 403 | No token / wrong role, or not your interview |
| 404 | Not found, or a question that isn't in this interview's version |
| 409 | Wrong state: `already_submitted`, `superseded`, `not_submitted`, or a referral claimed by someone else |
| 413 | Request body over 64 KB |
| 422 | `invalid_answer`, `not_applicable` (the question doesn't apply given earlier answers), or `missing_answers` on submit |
| 501 | A designed route that isn't built yet |
| 503 | `busy`: the database was locked for too long; safe to retry |

## Rules for the frontend

What to do with each error:

| Code | Status | The frontend should |
|---|---|---|
| `invalid_answer` | 422 | Show the message next to the question in `details.question_id`. |
| `not_applicable` | 422 | Reload the interview. The list of questions has changed. |
| `missing_answers` | 422 | Take the applicant to the first question in `details.missing`. |
| `already_submitted` | 409 | Show the decision. Calling submit again returns it. |
| `superseded` | 409 | Explain that the questions changed, and offer "Start again". |
| `not_submitted` | 409 | Hide the transcript until the interview is submitted. |
| `unauthenticated`, `forbidden` | 401, 403 | Send the applicant to sign-in. |
| `busy` | 503 | Try again, up to 3 times, waiting longer each time. |
| `internal_error` | 500 | Show "try again later" with the `request_id`. |

What is safe to repeat:

| Call | Safe to repeat? |
|---|---|
| Save an answer | Yes |
| Submit | Yes. It returns the same decision. |
| Resume, transcript | Yes |
| Start | No. A repeat makes a second empty draft. |

- Save each answer as the applicant gives it. Don't batch them.
- Always draw the `questions` list from the latest response. Don't work out follow-ups in the browser.
- When `knockout` is true, show a confirm screen, then submit.

## Applicant: start to decision (built)

### Start: `POST /interviews`

The server pins the latest published template version.

```json
201
{
  "interview_id": "123",
  "template_version": 8,
  "status": "in_progress",
  "knockout": false,
  "questions": [
    {"id": "dob", "type": "date", "text": "What is your date of birth?", "answer": null},
    {"id": "tobacco_use", "type": "yes_no", "text": "Do you use tobacco?", "answer": null}
  ]
}
```

`questions` is always the full, ordered list of questions that apply right now, with any saved answers. Each one also has `required` (only "anything else" is optional) and, for select questions, `options`. The frontend just renders it.

### Answer (autosave): `PUT /interviews/{id}/answers/{question_id}`

```json
Request:  {"value": true}

200
{
  "interview_id": "123",
  "status": "in_progress",
  "knockout": false,
  "questions": [
    {"id": "tobacco_use", "type": "yes_no", "text": "Do you use tobacco?", "answer": true},
    {"id": "tobacco_freq", "type": "single_select", "text": "How often?",
     "options": ["daily", "weekly", "occasionally"], "answer": null}
  ]
}
```

Follow-ups appear or disappear in the response. Changing an answer deletes the follow-up answers that no longer apply.

If the answer is a knockout (age outside 18–60, or cancer within 5 years with a known date), the response has `"knockout": true`. The frontend shows a confirm screen and then submits.

Errors: `422 invalid_answer` for the wrong type or an unknown option, `422 not_applicable` for a question that doesn't apply given earlier answers. `409 already_submitted` once the interview is submitted. `409 superseded`, with `"superseded": true` in the details, when the version was retired, in which case the frontend asks the applicant to start again.

### Resume: `GET /interviews/{id}`

Same shape as start. Used when the applicant comes back.

### Submit: `POST /interviews/{id}/submit`

Safe to retry: one interview can only ever have one decision, so repeating the call returns the same decision.

```json
200
{"interview_id": "123", "decision_id": 789, "outcome": "REFER",
 "message": "An underwriter will review your application."}
```

```json
422
{"error": {"code": "missing_answers", "message": "Some questions still need an answer.",
           "details": {"missing": ["occupation"]}}, "request_id": "req-124"}
```

A retry after success returns 200 with the same decision. The applicant gets the outcome and a plain message, not the internal rule reasons (an assumption, listed in open-questions.md).

### Review what was said: `GET /interviews/{id}/transcript`

This comes from the frozen decision, so it shows exactly what the applicant saw and answered.

```json
200
{
  "interview_id": "123",
  "template_version": 8,
  "submitted_at": "2026-12-11T18:20:00Z",
  "disclosures": [
    {"question_id": "tobacco_use", "text_shown": "Do you use tobacco?", "answer": true},
    {"question_id": "tobacco_freq", "text_shown": "How often?", "answer": "daily"}
  ],
  "outcome": "REFER"
}
```

## Underwriter (designed)

| Route | Returns |
|---|---|
| `GET /referrals?status=open` | The queue: `[{"referral_id": 55, "interview_id": "123", "reasons": ["R4"], "created_at": "…"}]` |
| `GET /referrals/{id}` | Everything disclosed, plus why it was referred (below) |
| `POST /referrals/{id}/claim` | 200 when claimed. 409 if someone else already has it. |
| `POST /referrals/{id}/resolve` | Body `{"final_outcome": "APPROVE", "notes": "…"}`. The system decision is not changed. |

```json
GET /referrals/55 → 200
{
  "referral_id": 55,
  "status": "open",
  "decision": {
    "outcome": "REFER",
    "template_version": 8,
    "rule_results": [
      {"rule_id": "R1", "result": "PASS"},
      {"rule_id": "R4", "result": "REFER", "reason": "daily tobacco + heart condition"}
    ]
  },
  "disclosures": [{"question_id": "heart", "text_shown": "Do you have a heart condition?", "answer": true}]
}
```

## Support (designed, read-only)

| Route | Returns |
|---|---|
| `GET /support/interviews?email=sudd@example.com` | The applicant's interviews: id, version, status, dates |
| `GET /support/interviews/{id}` | The transcript (same as the applicant's) and status |

Support has no routes that write anything.

## Ops (designed)

| Route | Returns |
|---|---|
| `GET /decisions/{id}/explain` | Template version, engine version, as-of date, every rule result with its reason, and the disclosures |
| `POST /decisions/{id}/replay` | Re-runs `decide()` with the stored version and answers |

```json
POST /decisions/789/replay → 200
{"decision_id": 789, "stored": "REFER", "replayed": "REFER", "match": true,
 "template_version": 8, "engine_version": "1.0.0"}
```

`"match": false` raises an alert.

## Business, through CI (designed)

| Route | Returns |
|---|---|
| `POST /templates` | CI service account only. Body `{"content": {…}, "source_commit": "abc123"}`. The server assigns the next version number. 201, or 422 if the checks fail. |
| `GET /templates`, `GET /templates/{version}` | Content, hashes, status |
| `POST /templates/{version}/retire` | Body `{"reason": "R4 bug"}`. Returns `{"superseded_interviews": 42}`. |

## Known gaps

- **No "my interviews" list.** An applicant on a new device can't find their interview id. First item after launch.
- **Start is not safe to repeat.** The fix is to reuse the applicant's open draft.
- **Option text is also the stored value.** Rewording or translating an option changes the value. Labels need to be separate before a second language.
- **Lists have no paging.** The referral queue will need it.
- **No cross-site setup (CORS) and no rate limits yet.** Both belong at the edge.

## Changing the API

- Changes inside `/api/v1` only add things: new routes, new optional fields, new error codes.
- Anything that would break a frontend goes into `/api/v2`, and `/api/v1` stays until every client has moved.

## Who can call what

| Routes | Applicant | Underwriter | Support | Ops | CI (business) |
|---|---|---|---|---|---|
| `/interviews/*` | Own only | – | – | – | – |
| `/referrals/*` | – | Yes | – | – | – |
| `/support/*` | – | – | Read | – | – |
| `/decisions/*` | – | – | – | Yes | – |
| `POST /templates`, retire | – | – | – | – | Yes |
| `GET /templates/*` | – | Yes | Yes | Yes | Yes |
