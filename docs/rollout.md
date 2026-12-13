# Rollout plan

From nothing to live in 14 weeks, with a team of four: me (lead), one other senior, one intermediate and one junior.

The order: agree the rules, build what each user needs, make it safe to run, then let real applicants in a few at a time.

## Phase 1: agree and set up

| Week | What we do | Why | Who |
|---|---|---|---|
| 1 | Sign off the questions, the rules and the 19 test applicants with underwriting and product. Ask other teams for what only they can give: the sign-in system, a cloud account and a date for the security test. | The signed-off test applicants are the contract we build against. Other teams take the longest, so we ask on day 1. | Me |
| 2 | The other senior reviews the decision engine and submit code that already exist in this repo. We set up automatic tests on every change, and a staging environment. | It's the riskiest code, and only one person has read it. Nothing should reach production by hand. | Both seniors |

**Milestone:** the rules are signed off, and every change is tested automatically.

## Phase 2: build what each user needs

| Week | What we do | Why | Who |
|---|---|---|---|
| 3 | Move the database to Postgres, and replace the placeholder sign-in with the real one. | Postgres is what production runs on. Nobody real can use the system while anyone can claim any user id. | Me, intermediate |
| 4 | Finish the applicant's web pages, which the junior starts in week 1: answer, leave and come back, submit, see the outcome, read the transcript. | This is the part the customer sees. | Junior, intermediate |
| 5 | Build the underwriter's queue. A referred application arrives with everything the applicant disclosed and the reason, and an underwriter decides it. | Today a REFER has nowhere to go. | Intermediate, junior |
| 6 | Build the read-only lookup for support, and the way for the business to change questions and rules through a reviewed pull request. | Support has to answer "what did I say?" without being able to change anything. The business will change templates often, and shouldn't need an engineer to do it. | Intermediate, senior |

**Milestone:** on staging, an applicant, an underwriter, a support agent and the business can each do their job.

## Phase 3: make it safe to run

| Week | What we do | Why | Who |
|---|---|---|---|
| 7 | Protect the data. Encrypt the database and the backups, move passwords and keys into a secrets store, limit who can read answers, and add rate limits. The outside security test starts. | These are health answers, and the applicant pages are on the public internet. | Senior, intermediate |
| 8 | Make it watchable and recoverable: a dashboard and alerts, backups with a restore test, a failover test, a load test and an on-call rota. | We have to hear about a wrong decision or an outage before an applicant tells us, and prove we can recover from one. | Senior, me |
| 9 | Get the people ready. Name a support agent to answer applicants, and train them on the lookup. Underwriters practise on test referrals. Staff go through the whole flow as applicants. We fix what the security test found. | Applicants will call from the first day, and a referral nobody picks up is a failed launch. | Everyone |

**Milestone:** the security test is passed, a restore and a failover have been tested, and support and underwriting are trained. This is the go or no-go for the pilot.

## Phase 4: go live in steps

| Week | What we do | Why | Who |
|---|---|---|---|
| 10 | Start the pilot with invited applicants only. Underwriting checks every decision. | Real people, small numbers, and a person behind every decision. | Everyone, underwriting |
| 11 | Finish the pilot. Underwriting and compliance review the results and sign off. | Nothing we can't explain goes any further. | Me, underwriting |
| 12 | Open to 10% of applicants. | If something is wrong, few people are affected. | On-call engineer, underwriting |
| 13 | Open to 50%. | The same checks, under more load. | On-call engineer, underwriting |
| 14 | Open to everyone. The first template change goes through the pull-request path. | Live means the business can change it safely, not only that it's switched on. | On-call engineer, underwriting |

**Milestone:** everyone is on it, and one template change has gone through.

Each step needs an explicit go from me, underwriting and product:

| Step | Go only if |
|---|---|
| Pilot → 10% | Underwriting agreed with every pilot decision. |
| 10% → 50% | A week at 10% with no wrong decision in underwriting's sample, submit errors under 1%, and referrals picked up within 2 business days. |
| 50% → 100% | The same held for a week at 50%, and the approve rate stayed inside the band agreed with underwriting. |

**We go back a step when:** any wrong APPROVE, any missing decision record, or submit errors over 5% for 15 minutes.

- New interviews can be paused with the kill switch. Drafts are kept, so applicants carry on when it reopens.
- Decisions already made stand. Underwriting reviews the ones from the affected period.

## Who does what

| Who | Owns | Why them |
|---|---|---|
| Me | The decision engine, submit, and the rules with the business | A wrong decision is the worst failure, so the lead carries it. |
| Senior | Infrastructure, automatic tests, the template change path, monitoring | Second pair of eyes on the engine, and the most experience running systems. |
| Intermediate | Sign-in, and the underwriter and support APIs | Well-defined pieces with clear tests. |
| Junior | The applicant and staff web pages, paired with the intermediate | Visible work that touches no decision logic. |

Any change to the engine or submit needs both seniors.

## What we do first

Week 1 is agreement, not code. We get the rules and the test applicants signed off, and we send every request that depends on another team. Everything later is built and tested against that sign-off.

## What we defer

- An authoring UI. The pull-request path is enough.
- A full underwriter workbench and support console. Basic pages cover launch.
- AI help with free text, and detecting re-applications with changed answers.
- More products, brands, languages or regions.

Right after launch, in order:

1. A "my interviews" list, and start reusing an open draft, so a returning applicant finds their interview and a retried start can't make two.
2. The hand-off after a decision: the policy system for an APPROVE, and telling the applicant a referral outcome.
3. A read-only copy of the database for business reports.
4. Retention and deletion run automatically, once compliance sets the periods.
5. A region restore drill and a key rotation drill.
6. Display labels for options, separate from stored values, before a second language.

## What could derail it

| Risk | What we do |
|---|---|
| The business answers arrive late | We build on the written assumptions in open-questions.md. Most answers only change the template. The pilot waits for the sign-off. |
| Another team is late with sign-in, the cloud account or the legal review of the wording | We ask in week 1 and build against a local stand-in. If it's still missing in week 4, the dates move and I say so that week. |
| The security test finds something big | We fix it before the pilot. The pilot date moves, and the bar doesn't. |
| More referrals than underwriting can handle, because "can't tell" goes to REFER | We measure the referral rate in the pilot and agree capacity with underwriting before opening to 10%. |
| Too much depends on the two seniors | Every area has a second person, and the junior and intermediate get small pieces with clear tests. |
| We run out of time | We cut the staff pages down to the minimum first. We never cut the security work, the recovery tests or the pilot. |
