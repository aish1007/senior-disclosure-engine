# Prompt log

A selection of 28 prompts, in the order I sent them. `[…]` marks a cut. Prompts 25–28 were spoken, so filler words are removed. Exact times weren't recorded for most entries.

## 1. 2026-12, time not recorded

**Prompt:**

> Take home assessment for […] policyme company. Summarize or state clearly in easy terms whatever they have asked. What are the obvious things they are looking for? […] What are the things I should know beforehand before starting this project?

**What I did:** Summarized the brief: what to hand in, what is really graded (fail closed, run every rule, versioning, audit trail), what to learn first, which slice to build, and how to prepare for the video questions.

## 2. 2026-12, time not recorded

**Prompt:**

> business rule did not mention anything about users with just heart condition, so I believe its a gray area

**What I did:** Agreed it's a gray area; laid out approve vs refer and suggested writing it up as an open question.

## 3. 2026-12, time not recorded

**Prompt:**

> I want you to act as my senior software architect, business analyst, and pair programming partner.
> We will collaboratively design and build a system. I don't want you to make all the architectural decisions for me or jump straight into implementation. I want us to reason through the problem together, challenge ideas, explore alternatives, and arrive at a design that we both understand and agree on.
> 1. How I want us to collaborate
> Treat this as an interactive design and discovery process.
>
> * You propose solutions, workflows, architectural approaches, and design decisions.
> * I will challenge your suggestions by asking "why?", "what if?", and proposing alternative approaches.
> * Explain the reasoning behind your recommendations, including trade-offs and potential consequences.
> * If my suggestion is flawed, impractical, introduces unnecessary complexity, or creates potential problems, tell me honestly. Don't agree just to be agreeable.
> * If your own suggestion has weaknesses, acknowledge them.
> * Don't make important assumptions without explicitly identifying them.
> * Don't rush ahead to the next stage until we've sufficiently explored and agreed on the current stage.
>
>
> 2. Assessment Approach
> Before moving into system design, I want us to thoroughly understand the interview process, its business rules, and all possible scenarios, including edge cases.
> Use the business rules documented in `README.md` as the source of truth.
> Focus on the following:
>
> * Interview flowcharts: Generate flowcharts illustrating the end-to-end interview process and how it flows for each participant. Clearly show the different paths, interactions, and possible outcomes.
> * Edge cases: Identify and document all potential edge cases in the interview process. Consider different participants, scenarios, and possible interruptions or exceptions.
> * Gray areas: Highlight ambiguous or unclear business rules that could lead to multiple interpretations.
> * Assumptions: Explicitly identify any assumptions you make where the requirements are incomplete or unclear. Don't treat assumptions as confirmed business rules.
> * Additional recommendations: Suggest any other assessments or preparatory steps you believe we should complete before moving into system architecture.
>
> The goal is to gain a comprehensive understanding of the interview workflow, identify potential gaps, and clarify the business behavior before making any architectural decisions.

**What I did:** Drew participant, questionnaire and submit flowcharts, and listed edge cases, gray areas, assumptions and recommended next steps.

## 4. 2026-12, time not recorded

**Prompt:**

> About chart-2: What about the followup question un-answered? For eg: Tobacco use, and how often. Whats the end result?

**What I did:** A blank required follow-up blocks submit; 'don't know' refers only when a rule needs that answer. Suggested not offering 'don't know' for tobacco frequency.

## 5. 2026-12, time not recorded

**Prompt:**

> So, my suggestion would be to draw out all possible flow charts of participants interview with rules run. So we will understand the edge cases even better

**What I did:** Explained why drawing every path isn't practical (about 1,400), drew one chart per rule plus how results combine, and listed eight example applicants to trace end to end.

## 6. 2026-12, time not recorded

**Prompt:**

> ```markdown
> - Interviews can have a **variable number of questions and disclosures** depending on the answers given. How do you make sure the decision record captures *every* disclosure that applied to this applicant?
> - How do you make sure **every required question was answered** and **every rule was run** before a decision is made?
>
> ```
>
> are we making sure of these two, if yes, how?

**What I did:** Yes: one server-side applicable_questions() drives what is shown, checked and recorded; submit refuses missing answers; every rule must have a result before the save.

## 7. 2026-12, time not recorded

**Prompt:**

> so I dont think the superseding thing is necessary. WHatever they are submitting in the end, its recorded. Only by submit, we are running the rules and making a decision. So why we need to catch the user edits?

**What I did:** Agreed: dropped answer history; one draft answer per question, overwritten in place, frozen at submit.

## 8. 2026-12, time not recorded

**Prompt:**

> you didnt correct me here. The edits are necessary and it should be autosaved because the applicants must come back and continue their interview.

**What I did:** Clarified: the current answer is autosaved on every change so applicants can resume; only old versions of an answer are not kept.

## 9. 2026-12, time not recorded

**Prompt:**

> What about people who are declined, will we ask them further questions? eg: - cancer within 5 yrs? they say yes. Will we run rest of the questions? so my suggestion is those who are declined, should be skipped with rest of the questions. But those who are referrred and postponed, should have full disclosure. What do you think? answer short and crisp

**What I did:** Agreed, with a confirm screen and a final, locked knockout; remaining rules recorded as SKIPPED; unknown cancer date is not a knockout.

## 10. 2026-12-11T19:25:00Z (approximate)

**Prompt:**

> what are the things that we need to grill down a system architecture for a insurance company which has these busienss rules. what are the questions to ask when a solution architecture designs it?
>
> [pasted the brief's business rules, and my first architecture flowchart]
>
> Do you think this is teh right architecure?
>
> are these qns answered here?
>
> - Interviews can have a **variable number of questions and disclosures** depending on the answers given. How do you make sure the decision record captures *every* disclosure that applied to this applicant?
> - How do you make sure **every required question was answered** and **every rule was run** before a decision is made?
> - What is the most dangerous failure in this system, and how does your design deal with it?
> - What did you cut, and what would you build next?
>
> with this context
>
> [pasted "Who uses the system" from the brief]

**What I did:** Reviewed my first architecture diagram against the brief: the shape is right, but the data contracts were missing. Checked which of the four video questions it answers, and listed what to clarify with product and what a solution architect should ask.

## 11. 2026-12-11T20:31:00Z (approximate)

**Prompt:**

> why carry_over is not needed?

**What I did:** Explained that pinning each session to its start version means there's nothing to carry over, and how to handle an urgent fix by retiring.

## 12. 2026-12-11T22:56:00Z (approximate)

**Prompt:**

> now answer based on our findings
>
>
> ```markdown
> 2. **Data model / database schema.** Real DDL (SQL), not a sketch. Include how interviews are versioned and how answers and decisions are stored.
> ```

**What I did:** Wrote schema.sql (PostgreSQL DDL with triggers enforcing the guarantees) and ran 39 break-it checks against a real PostgreSQL 16.

## 13. 2026-12-12T01:30:00Z (approximate)

**Prompt:**

> add two diagrams, remember to add stubs in coding slice when we implement it later

**What I did:** Added the applicant sequence diagram and the per-user paths diagram to api.md; noted the stub requirement for the slice.

## 14. 2026-12-12T01:45:00Z (approximate)

**Prompt:**

> [attached the starter repo as a zip] Here is the zipped version of everything asked. Generate production ready file based on the ask. The root's readme.md file has the problem statement and other requirements

**What I did:** Built the production-ready slice (the submit path: app/engine.py, app/interviews.py, docs/schema.sql), stubbed every other route in app/api.py, added templates/ with golden test applicants, wrote 194 tests, updated docs/, and filled in SUBMISSION.md and this log.

## 15. 2026-12-12 or 13, time not recorded

**Prompt:**

> also answer me, are we making a call to backend for each question? wouldnt that overwhelm the backend?

**What I did:** One call per answer is fine at this scale, and keeps the server as the one source of which questions apply.

## 16. 2026-12-12 or 13, time not recorded

**Prompt:**

> Is the data model sound? Does the API make sense for a frontend? Can the business change interviews safely? Answer plainly, dont do code change

**What I did:** Answered each plainly. No code change.

## 17. 2026-12-12 or 13, time not recorded

**Prompt:**

> Ok now I want to understand the core working of this code. Am a developer. I am going to look into all the files you generated. Tell me how the flow works. Where would I start. What should I look for to understand the logic behind. Go step by step. Only if I understand the first step, I should go to the next step

**What I did:** Started a step-by-step tour of the code.

## 18. 2026-12-12 or 13, time not recorded

**Prompt:**

> how does a new developer know how to write on and edit this template?

**What I did:** Found that the template example in docs/templates.md was invalid, and proposed fixes.

## 19. 2026-12-12 or 13, time not recorded

**Prompt:**

> Why this architechture? can you defend>? this looks very simpole, where are the failure cases? No where it's not considered.

**What I did:** Defended the single service and listed the failure cases.

## 20. 2026-12-12 or 13, time not recorded

**Prompt:**

> See same skeleton if fine, can you read the readme.md - the interviewer had asked for system design, So our questions should how do we retry? Database replication? These are mission criitcal data - how do we prevent the system from any attacks - since it's on public domain? How do we protect the system. We need to consider all this, Don't touch the coding part, but let's consider these thigns

**What I did:** Drew a production view in Excalidraw covering retries, replication and attack protection. No code changes.

## 21. 2026-12-12 or 13, time not recorded

**Prompt:**

> Not happy with the diagram it's not something i would understand immediately. Keep it simple Don't have things uniform

**What I did:** Redrew it as one simple left-to-right flow.

## 22. 2026-12-12 or 13, time not recorded

**Prompt:**

> Need two diagrams, one is architechute production view, also include small diagram below it for key decision we made made, with the alternatives i rejected.

**What I did:** Sent while the previous request was running. Added a key-decisions panel under the production view, and reported the PolicyMe findings.

## 23. 2026-12-12 or 13, time not recorded

**Prompt:**

> 1.Also, need openapi file, for clearly documented api request and response 2. How did you arrive at key decisions? did you come up from our conversaiton? Also, why you thinik microservices won't fit it? just curious?

**What I did:** Wrote docs/openapi.yaml and checked it against all 19 routes; explained where each key decision came from and why microservices don't fit.

## 24. 2026-12-12 or 13, time not recorded

**Prompt:**

> 1.Yeah, sign in and monitoring is must. 
> 2. Worth a shoirt section cna be dones, with one or two lines each or we can add it to next set of deployments.
> 3. read the readme.md
>
> [pasted sections 4–8 of the brief]
>
> I want clear answers for these - detailed […].
> Also, i have already done some work on it on the md files, review it critically and say what's needed and what's not and add necessary

**What I did:** Added sign-in and monitoring to the diagram; reviewed the docs for items 4–8, fixed where they disagreed with the code, and rewrote operations, rollout and open questions.

## 25. 2026-12-13T17:35Z to 18:07Z

**Prompt:**

> Now, one more question. Did we consider everything onto the architecture? Because on the front end side, did we consider CDNs? I don't think we did. We just have an edge server.

**What I did:** No CDN was named. Added one line: static frontend files come from a CDN, and API responses are never cached there. Also added it to the diagram.

## 26. 2026-12-13T18:07Z

**Prompt:**

> The plan that you have given […]. If I'm reviewing someone's assignment, I would make sure that I understand it the moment I see the file. Not some random numbers, and just telling them this will be done at the third week, this will be done at the fourth week. I want a clear plan on what will be done on which week. Don't break it into many tiny pieces, that would make it even more ugly. Say what we need and what we will be doing: we'll be encrypting the data because the data needs to be encrypted; we need to set up a support team to get the requests live, so I will be assigning an agent to talk to the customers. These kind of stuffs. Everything in high level.

**What I did:** Rewrote docs/rollout.md as a plain week-by-week plan in four phases: what we do, why, and who, each week.

## 27. 2026-12-13T18:31Z

**Prompt:**

> Can you review operations.md and say which is overkill, and what might be the right thing to keep? I love the topics, but I just want to verify the internal data. Also, can you make sure that the images display on the README file?

**What I did:** Measured the calls per interview and the size of a decision record, fixed five overstated lines, replaced one overkill number, and added the architecture diagram to docs/README.md.

## 28. 2026-12-13T18:42Z

**Prompt:**

> Yeah. Please redraw the sequence diagram around what the front end developer actually needs. Also, verify all the diagrams, except for the architecture overview because we did that.

**What I did:** Redrew the API sequence diagram for frontend developers, dropped the per-user diagram, and fixed errors in the decision flow, template lifecycle, interview flow and submit path diagrams.

## 29. 2026-12-13T22:52Z

**Prompt:**

> I commited everything and covered most of it? Just to be sure, is there anything i'm missing apart from video?

**What I did:** Checked the repo against the brief's "Before you submit" list and deliverables, and ran `make all` and `make test` from a clean clone.
