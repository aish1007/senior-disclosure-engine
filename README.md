# Take-Home: Mini Disclosure Engine

Welcome, and thanks for spending time on this. Please read the whole page before you start.

## The scenario

You are joining a small team building an **online insurance application flow** for a fictional insurer, **Acme Cover**. Before a customer can buy a policy, they answer a health and lifestyle questionnaire (a "disclosure interview"). When they submit it, the system must reach a **decision**:

| Outcome | Meaning |
|---|---|
| `approve` | The applicant is eligible. |
| `decline` | The applicant is not eligible. |
| `postpone` | We can't decide yet. The applicant may re-apply later. |
| `refer` | A human underwriter must review the application. |

Every decision must come with **reason codes**, and a durable record of exactly what the applicant was asked, what they answered, and what was evaluated.

This system is **mission-critical**. A wrong decision, a lost answer, or a missing record can have significant financial, legal and reputational consequences for the company and for customers. Build and design it the way you would if you were on call for it.

You are free to use AI tools however you like. We are interested in the decisions *you* make and can defend. See "What we're looking for" below.

## Dealing with ambiguity

This brief is incomplete in places, on purpose. Some requirements are vague, some terms are undefined, and some things you will need are not mentioned at all.

**Where a requirement isn't specific, or you hit a grey area, bias toward action.** Make a call, keep moving, and write the decision and your reasoning into the "Open questions and assumptions" section of your design document. Tell us what you would have asked the business, and what you assumed in the meantime.

Stopping to ask us is not an option here, and neither is leaving a hole. We would rather see a defensible call we disagree with than a gap.

## Who uses the system

The flow is customer-facing, but it is not only the applicant who needs it to work. At minimum:

**Applicants** need to:

- Start an interview and answer the questions it puts to them, including follow-up questions that appear because of earlier answers.
- Leave part-way through and come back without losing or corrupting their answers.
- Submit, and be told the outcome.
- Review **exactly what they were asked and exactly what they answered** for a given session, after the fact. This is what they are held to, so they must be able to see it.

**Underwriting staff** need to:

- Pick up a referred application and see everything the applicant disclosed, and why the system referred it.

**Support staff** need to:

- Look up an applicant's session to answer "what did I actually say?" questions, without being able to change anything.

**The business (product, compliance)** needs to:

- Change questions and rules over time, and know what the applicant saw under each version.

**The team running the service** needs to:

- Explain, later, why any individual decision came out the way it did.

You are not being asked to build an underwriter workbench or a support console. You are being asked to design a system in which those things are possible, and to say what the API gives each of them.

## What we're asking you to produce

The balance we expect is roughly **two thirds design, one third working code**. A strong submission does not need to be a finished product. It needs to show us how you think and what you'd build.

### 1. Technical design (the main event)

A document (Markdown is fine, put it in `docs/`) that covers:

1. **Architecture overview.** Components, data flow, and the key decisions you made, with the alternatives you rejected.
2. **Data model / database schema.** Real DDL (SQL), not a sketch. Include how interviews are versioned and how answers and decisions are stored.
3. **Interview authoring and iteration.** We use two terms deliberately: an **interview template** is the business's versioned definition of questions, follow-ups and rules; a **disclosure interview** is one applicant's run through one published version of a template. The business will change templates often. Design how templates are created, changed, versioned, tested and published, and what happens to applicants who are mid-interview when a new version is published. That design is required. Building tooling or a UI for authoring templates is optional — if you build it, say in `SUBMISSION.md` why that was worth the code budget over something riskier.
4. **Frontend API.** What the web frontend calls to run an interview from start to decision, and what it gives the other people listed in "Who uses the system". An OpenAPI file, or a clear written spec with example requests and responses.
5. **Decision logic.** How rules are represented and evaluated, how conflicts between rules are resolved, and what happens when information is missing or ambiguous.
6. **Operating the system.** Treat this as a production system with real consequences. Tell us what you would put in place to run it responsibly.
7. **Rollout plan.** Phases and milestones for taking this from nothing to live. **Assume a team of four engineers: you, one other senior, one intermediate and one junior.** Say what you'd do first, what you'd defer, and what could derail the plan.
8. **Open questions and assumptions.** Anything you would ask the business or product team, and what you assumed in the meantime.

### 2. Code

We are not asking for a full implementation. We are asking for two specific things.

**a. The whole API, legible in one place.** We want to be able to read your entire API surface and follow the flow from start to decision without guessing. Either the OpenAPI document from section 1.4, or routes stubbed out in the app with `# TODO: implement` bodies, whichever you prefer. Stubs are fine. Gaps are not.

**b. One slice that is genuinely production-ready.** Pick the part of the system you think is most complex or carries the most risk, build it, and hold it to whatever standard you'd want in place before it carries real decisions. Say in `SUBMISSION.md` which code this is, why you picked it, and what "production-ready" means to you for that slice.

We grade this slice as if it were going into our production systems. This is mission-critical software; a defect in the part you call done carries the same financial, legal and reputational weight as one anywhere else in the system. We grade everything else, the scaffolding and stubs, loosely. A thin, well-chosen slice that works beats broad code that doesn't.

Use the starter project here, change anything you like, or throw it away and use a different stack (Python is preferred but not required; if you change stack, keep `make all` and `make test` working).

### 3. A short video (under 10 minutes)

Screen-share is fine; no editing needed. Walk us through your architecture, and answer **at least these questions**:

- Interviews can have a **variable number of questions and disclosures** depending on the answers given. How do you make sure the decision record captures *every* disclosure that applied to this applicant?
- How do you make sure **every required question was answered** and **every rule was run** before a decision is made?
- What is the most dangerous failure in this system, and how does your design deal with it?
- What did you cut, and what would you build next?

### 4. `SUBMISSION.md` and `PROMPT_LOG.md`

Fill in `SUBMISSION.md`. It asks how much time you spent, what you assumed, what you cut, which code you are standing behind, and how you used AI.

**Prompt log.** We ask you to submit every prompt you gave to AI tools while working on this, in `PROMPT_LOG.md`. We want to see how you work with the tools, including the corrections and the dead ends, not only the final result. To make that easy, this repo includes `AGENTS.md` (and a `CLAUDE.md` that points to it), which tells compatible coding assistants to append each of your prompts to `PROMPT_LOG.md` as you go.

- Many assistants read these files automatically. Some don't. If yours doesn't, or you use a chat UI, paste your prompts into `PROMPT_LOG.md` yourself, in order, with the format that `AGENTS.md` describes.
- Please don't edit earlier entries. If something sensitive ends up in there (for example an API key), replace it with `[REDACTED]`.
- A missing or obviously incomplete log won't disqualify you, but tell us in `SUBMISSION.md` what is missing and why.
- We use the log only to evaluate this submission.

## Business rules

The product team gave us these plain-language rules. They are **deliberately not perfect**; see "Dealing with ambiguity" above.

**Questionnaire** (see `data/sample_interview.md` for an example phrasing you can use, extend, or ignore):

- Age and basic details.
- Tobacco use. If the applicant uses tobacco, we ask how often.
- Medical history: heart conditions, cancer, recent hospitalization or planned surgery. Each "yes" leads to follow-up questions.
- Occupation hazards.
- An "anything else we should know?" free-text question.

Disclosures are not all the same shape. Expect different answer types, for example yes/no, single select, multiple select ("which of these apply?"), date, numeric, and free text, and design for them rather than assuming every answer is a string.

**Decisions:**

- Applicants outside the age range 18–60 are declined.
- A cancer diagnosis within the last 5 years is a decline.
- Someone who is hospitalized or awaiting surgery now, or who had a recent hospitalization, should be postponed.
- Heavy tobacco use together with any heart condition is referred to an underwriter.
- A hazardous occupation is referred to an underwriter.
- If the free-text answer contains something that sounds medical or concerning, a human should look at it.
- Everyone else is approved.

## Running the starter project

Requirements: Python 3.11+ and `make`.

```bash
make all     # installs dependencies and starts the API on http://localhost:5000
make test    # runs the tests
```

Check it is up: `curl http://localhost:5000/health`

The starter includes a minimal database read example. This connects to the configured
SQLite database (`acme.db` by default), reads its schema, and returns its user-defined
table names:

```bash
curl http://localhost:5000/database/tables
```

`make all` is how we will launch your submission. Keep it working, and keep it to a single command: if your project needs more steps, add them to `make all`. Prefer sensible defaults in code over configuration the reader has to supply. If you use a different stack, provide an equivalent `make all` and `make test` and document it here.

## What's in the starter

```
app/              minimal Flask app with a health endpoint, a SQLite connection helper and a loader for the sample interview
acme.db           empty SQLite database, tracked in git, so there is a database to build on
.env.example      default configuration (copy to .env to override)
data/             sample_interview.md - an example questionnaire, written in plain language
tests/            a smoke test
docs/             put your design documents here
SUBMISSION.md     fill this in
PROMPT_LOG.md     your prompts to AI tools
AGENTS.md         instructions for AI assistants (keeps PROMPT_LOG.md up to date)
```

The starter is deliberately thin and **makes no design decisions for you**. The sample interview format is only a convenience; you may redesign it.

## What we're looking for

We read every submission. If we invite you to a follow-up interview, this is what we will discuss. In rough order of importance:

- **Judgment.** Did you identify what matters most in a system like this, and make defensible tradeoffs? Do you know where the dangerous parts are?
- **Design quality.** Is the data model sound? Does the API make sense for a frontend? Can the business change interviews safely?
- **Software engineering best practices.** Do you handle failure, ambiguity and operations the way you would on a system that you carry the pager for?
- **Working code.** The slice you call production-ready is genuinely that: small, real, tested, consistent in style.
- **Communication.** Clear writing, honest about gaps and assumptions.

We are not grading volume or how many features you build. We do care about polish in the slice you call production-ready. AI-assisted work is welcome, but if we meet we will ask you to explain and defend anything you submit. Text or code you can't explain will count against you.

## Before you submit

- [ ] `make all` sets up and launches the service from a clean checkout.
- [ ] `make test` passes.
- [ ] All code is checked in.
- [ ] Technical design and any supporting documents are in `docs/`.
- [ ] The slice you're calling production-ready is included and named in `SUBMISSION.md`.
- [ ] `PROMPT_LOG.md` is present. Anything missing from it is explained in `SUBMISSION.md`.
- [ ] `SUBMISSION.md` is filled in.
- [ ] Video walkthrough is recorded and ready to upload through CodeSubmit's submit process.

## How to submit

Upload the project through CodeSubmit, including `docs/`, `SUBMISSION.md`, and `PROMPT_LOG.md`. Then submit your video recording (the walkthrough described above) through CodeSubmit's submit process. Please do not send us a link to your video.
