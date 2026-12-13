# Open questions and assumptions

These are the questions for the business and product team, and what we assumed while waiting.



## Rules

Ask underwriting and product.

| # | Question | Assumed for now | If the answer changes |
|---|---|---|---|
| 1 | Which heart conditions count? | Any "yes" counts. The follow-up list (heart attack, arrhythmia, high blood pressure, other) is for the underwriter. | Template |
| 2 | Which occupations are hazardous? | Work at heights, heavy machinery, explosives, offshore or mining. "Other" → REFER. | Template |
| 3 | If someone answers "yes" to a medical question that no rule covers (for example a heart condition without daily tobacco), should they still be approved? | Yes, following the brief literally. This is a wrong-APPROVE risk to confirm. | Template (a new REFER rule), and more referrals |
| 4 | Which free-text answers mean "nothing to report"? | Empty, "no", "none" or "n/a". Anything else → REFER. | Template |
| 5 | How should "don't know" and year-only dates be treated? | Can't tell → REFER. | Code, if they want anything other than REFER |
| 6 | How recent is a "recent" hospital stay? | Within 12 months. | Template |
| 7 | What counts as "heavy" tobacco use? | Daily. | Template |
| 8 | Do vaping or cannabis count as tobacco? | Vaping yes, cannabis no. | Template (wording) |
| 9 | Is age measured at submission or at policy start? | At submission. 18 and 60 are both allowed. | Code |
| 10 | Should concerning free text be reviewed even when the applicant is declined? | No. | Code |

## Product and process

Ask product, underwriting and legal.

| # | Question | Assumed for now | If the answer changes |
|---|---|---|---|
| 11 | Does a new template version apply from when an interview starts or when it's submitted? | From when it starts (sessions are pinned). | Design |
| 12 | What does the applicant see on a decline, postpone or referral? Reasons? | A plain message with no medical detail. Their full transcript is available. | Code (small) |
| 13 | How long must someone wait before re-applying after a POSTPONE? | Not enforced. The message says to try again later. | Code |
| 14 | What's the referral SLA, and who tells the applicant the result? | 2 business days. Notifications are out of scope. | Process, then code for notifications |
| 15 | What can an underwriter decide? | APPROVE, DECLINE or POSTPONE. No second referral. | Code (small) |
| 16 | Who approves template changes? | Product and an engineer; underwriting as well when rules change. | Process |
| 17 | Should we detect someone re-applying with different answers? | Not now. Future feature. | Code |
| 24 | What happens after a decision? Which system issues the policy after an APPROVE? | Other systems read the decision through the API. Nothing is pushed. | Code (see "After the decision" in architecture.md) |
| 26 | Can one applicant have several interviews open at once? | Yes. Each one stands alone. | Code (small) |
| 27 | Will other brands or products use this engine? | One brand, one product. | Design |

## Data, compliance and scale

Ask compliance, security and the platform team.

| # | Question | Assumed for now | If the answer changes |
|---|---|---|---|
| 18 | How long are decision records kept, and how are deletion requests handled? | Kept. Deletions handled case by case until a policy exists. | Code (a retention job) |
| 19 | Which region's rules apply, and where must data live? | Canada. Data stays in Canada. | Hosting choice |
| 20 | How do applicants sign in? | An existing sign-in system. We receive a user id. | Code, in one module. Routes don't change. |
| 21 | Which date counts as "today" for age and the 5 years? | The submission date in Pacific time, saved on the decision. | Code (one setting) |
| 22 | How many interviews a day? | Under 10,000. One Postgres database is enough. | Nothing up to 10 times more. Design beyond that. |
| 23 | Languages and accessibility? | English. WCAG 2.1 AA. | Template format (labels apart from stored values) |
| 25 | What are the availability and recovery targets? | The targets in operations.md: 99.9% up, no lost decisions on a zone failure. | Infrastructure and cost |
