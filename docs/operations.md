# Operating the system

The worst failure is a wrong APPROVE. Most of what's here is about catching that early, and about being able to explain any decision later.

![Production view](diagrams/architecture-overview.png)

## What exists today, and what is design

Most of this page is a plan. Read each row left to right: what runs in this repo today, then what production adds on top.

| Area | Built in this repo today | Added for production (design only) |
|---|---|---|
| Saving a decision | One decision per interview, saved all or nothing. Submitting twice returns the same decision. 25 database triggers refuse bad writes, such as an incomplete decision or an edit after submit. | The same checks on Postgres |
| Keeping it running | One app process and one SQLite file | Two API instances in two zones behind a load balancer. A standby database, and backups with a copy in a second region. |
| Who can do what | Role and ownership checks on every `/api/v1` route, using a placeholder `X-User-Id` header | Real sign-in. Staff come in through a private network with SSO and MFA. |
| Bad input and attacks | Strict answer checks and a 64 KB body limit | Edge protection: CDN, firewall and rate limits |
| Seeing what happens | A request id on every response and error. One log line per decision, with no answers in it. | Central logs, dashboards, alerts and on-call |
| Protecting the data | Nothing yet. The demo has no real data and no secrets. | Encryption, a secrets store and retention jobs |
| Releasing changes | `make test` on a laptop | A CI pipeline, staging and canary deploys |

## Targets

Proposed. The business has to confirm them (open question 25).

| Target | Value | Why |
|---|---|---|
| Applicant routes are up | 99.9% of a month (about 44 minutes down) | An outage stops sales but harms no one |
| Save an answer | 95% under 500 ms | Autosave has to feel instant |
| Submit | 95% under 2 seconds | The applicant is waiting for the outcome |
| A referral is picked up | Within 2 business days | Assumed (open question 14) |

| Failure | Back within | Data lost |
|---|---|---|
| One API instance dies | Seconds. The other one serves. | None |
| The database primary dies | 5 minutes. The standby takes over. | None. The standby is a synchronous copy. |
| The whole region is lost | 4 hours. Restore from the backup copy. | Up to 5 minutes of writes, decisions included. Those applicants submit again. |

## Load and size

Arithmetic from the assumed 10,000 interviews a day (open question 22). The per-interview numbers were measured on this repo.

- 10 API calls for a healthy applicant, 16 with every follow-up. Call it 15, so 150,000 requests a day.
- About 2 a second on average, and roughly 25 a second at a busy peak.
- A decision record is 2 KB for a typical applicant and 5 KB at most, with every follow-up and the longest free text. So under 18 GB a year.
- One Postgres database and two small API instances are enough. The load test in week 8 of the rollout plan confirms it.

## Monitoring

Where the signals live:

- **Logs:** one line per request and per decision, with the request id, ids, versions, outcome and reason codes. Never answers. Sent to one central log store.
- **Metrics:** request rate, errors and response time per route, the decision mix per template version, the referral queue, and database health. One dashboard.
- **Alerts:** go to the on-call engineer's pager.
- **Today:** plain log lines on the console. The decision line already carries the ids, versions, outcome and reason codes, and the request id is saved on the decision row. No metrics or alerts yet.

What we watch:

| Signal | Why | Alert when |
|---|---|---|
| Decision mix per template version (approve, decline, postpone and refer %) | A bad rule shows up as a shift | The approve rate moves more than an agreed amount from its 7-day baseline, especially right after a publish or deploy |
| Decision rejected for a missing rule result | Should never happen | Any occurrence (page) |
| A rule error (an `_ERROR` reason code) | A rule couldn't run, so those applicants are being referred | Any occurrence |
| Replay mismatches | A code change altered old results | Any occurrence |
| Submit errors and latency | Applicants are stuck | More than 1% errors for 5 minutes, or 95% of submits over 2 seconds |
| Referral queue size and oldest item | Underwriters are overloaded and applicants are waiting | Oldest item past 2 business days |
| Missing-answer rejections and drop-off per question | A question is confusing | Daily report, no page |
| Database health and backups | Outage or data loss | Standard database alerts; any failed backup |

## Retries

| Call | Safe to repeat? |
|---|---|
| Save an answer | Yes. The same value gives the same result. |
| Submit | Yes. One interview has one decision, and a repeat returns it. |
| Any read | Yes |
| Start | No. A repeat makes a second empty draft. Fix after launch: reuse the open draft. |

- The client retries only on a 503 or a timeout: 3 tries, waiting longer each time. Never on a 4xx.
- The server retries nothing in the background. There is no queue.
- A busy database returns 503 `busy`, and nothing is saved.

## Reliability

- Managed Postgres. The primary is in one zone, with a synchronous standby in a second zone and automatic failover.
- Continuous backups with point-in-time restore. An encrypted copy sits in a second Canadian region.
- API servers hold no state. Two or more run behind a load balancer, in two zones.
- Requests in flight during a failover get a 503, and the client retries.
- A daily job deletes drafts idle for 30 days. It alerts if it fails.

## Attack protection

The applicant routes face the public internet.

| Threat | Answer | Status |
|---|---|---|
| Floods and bots | A web application firewall, and rate limits per IP and per user | Design |
| A fake identity | Signed tokens from the sign-in provider | Design. A placeholder header today. |
| Reading someone else's interview | An ownership check on every applicant route, and random ids | Built |
| Bad input | Strict type checks, a 64 KB limit, and SQL parameters only | Built |
| Staff misuse | SSO and MFA, staff routes on a private network, every view in `audit_log` | Design |
| A stolen database or backup | Encryption at rest, and a database user with the fewest rights | Design |
| Tampering with a decision | Decisions and audit rows can only be added, enforced by triggers | Built |

Also:

- TLS everywhere.
- In production, the app's database user also has no right to update or delete decisions or audit rows.
- Support has no write routes.
- Data stays in Canada (an assumption).

## Data lifecycle

- **Who can read health answers:** the applicant, the underwriter on a referral, support (read-only) and ops. Every staff read is logged.
- **Drafts:** deleted after 30 idle days.
- **Decision records:** kept for as long as the policy and the law require. Compliance sets the period (open question 18).
- **Deletion requests:** a decision record can't be deleted while it's the legal record. Handled case by case until there's a policy.
- **A suspected breach:** treated as a severity 1 incident, and compliance is told the same day.

## Secrets and keys

- Database passwords, token-signing keys and encryption keys live in a secrets manager. Never in the repo. Rotated on a schedule, and at once after a suspected leak.
- Today there are no secrets. The demo uses a local SQLite file.

## Release safety

- **Path:** local, then CI, then staging, then production. Every change is a pull request with tests. Nobody changes production by hand.
- **Today:** `make test` on a laptop. There is no pipeline file yet. It's set up in week 2 of the rollout plan.
- **Templates:** CI checks, test applicants and an impact report before merge (see templates.md).
- **Decision code:** before deploying a new `decide()`, replay recent decisions against it in staging. Any changed outcome blocks the deploy until it's reviewed.
- **Code deploys:** staging first, then a canary on a small share of traffic, watching the decision mix.
- **Database changes:** add first, remove later (add the column, backfill, switch over, drop the old one in a later release), so rollbacks stay safe.
- **Kill switch:** a flag that pauses new interviews ("please try again later") without losing drafts.

## Regular checks

- **Weekly:** underwriting reviews 50 APPROVE decisions picked at random.
- **Monthly:** review who holds the underwriter, support and ops roles.
- **Monthly:** restore the database from a backup into staging to prove backups work.

## Incidents

| Severity | Example | Response |
|---|---|---|
| 1 | A wrong decision reached an applicant, or health data was exposed | Page at once. Pause new interviews if needed. Tell underwriting and compliance. |
| 2 | Applicants can't save or submit | Page at once. |
| 3 | A staff route is down, or the referral queue is late | Next working day. |

Every severity 1 or 2 gets a written review within 5 working days: what happened, why, and what changes. No blame.

## Runbooks

| Incident | First steps |
|---|---|
| A bad rule was published | Publish the fix as a new version and retire the bad one. Find decisions made on the bad version and send them to underwriting for review. |
| The approve rate spikes | Pause new interviews if needed. Check the last publish or deploy. Replay a sample of recent decisions. |
| Replay mismatch | Freeze decision-code deploys. Find what changed. Agree with underwriting whether past decisions need review. |
| Database down | Interviews pause, but drafts are already saved. The standby takes over. Restore with point-in-time recovery if needed. |
| Concern about who saw what | Check `audit_log`. |

## On-call

One engineer is on call each week, rotating between the three non-junior engineers, with the junior shadowing. Pages are only for applicant-facing outages and the "should never happen" alerts.

## After launch

- **Reporting:** business reports (approval rate, drop-off) read from a read-only copy, never the primary.
- **Drills:** a region restore and a key rotation, once each before the first quarter ends.
